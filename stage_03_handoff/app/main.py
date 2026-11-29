from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic_ai import UsageLimits
from pydantic_ai.capabilities import ReinjectSystemPrompt
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelRequest, SystemPromptPart

from .agents.orchestrator_agent import (
    ORCHESTRATOR_USAGE_LIMITS,
    DataHandoff,
    agent,
)
from .agents.data_agent import data_agent
from .database import initialise_database
from .execution.context import project_context
from .execution.events import ExecutionEvent, new_invocation_id
from .models import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    ConversationSummary,
    CreateConversationRequest,
)
from .repositories import (
    create_conversation,
    delete_conversation,
    get_conversation,
    get_or_create_user,
    list_conversations,
    save_turn,
    set_active_agent,
)
from .execution.trace import (
    finish_trace,
    record_agent_event,
    record_event,
    start_trace,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_AGENT_USAGE_LIMITS = UsageLimits(request_limit=10, tool_calls_limit=3)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await initialise_database()
    yield


app = FastAPI(title="Chatbot básico - Taller de agentes", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def index():
    return RedirectResponse("/u/julio")


@app.get("/u/{user_id}", include_in_schema=False)
async def user_index(user_id: str):
    return FileResponse(BASE_DIR / "templates" / "chat.html")


@app.get("/api/users/{user_id}/conversations", response_model=list[ConversationSummary])
async def conversations(user_id: str):
    database_user_id = await get_or_create_user(user_id)
    return await list_conversations(database_user_id)


@app.post("/api/users/{user_id}/conversations", response_model=ConversationSummary)
async def new_conversation(user_id: str, payload: CreateConversationRequest):
    database_user_id = await get_or_create_user(user_id)
    conversation_id = await create_conversation(database_user_id, payload.title)
    conversation = await get_conversation(conversation_id, database_user_id)
    return conversation


@app.get(
    "/api/users/{user_id}/conversations/{conversation_id}",
    response_model=ConversationResponse,
)
async def conversation(user_id: str, conversation_id: int):
    database_user_id = await get_or_create_user(user_id)
    result = await get_conversation(conversation_id, database_user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")
    return result


@app.delete(
    "/api/users/{user_id}/conversations/{conversation_id}",
    status_code=204,
)
async def remove_conversation(user_id: str, conversation_id: int):
    database_user_id = await get_or_create_user(user_id)
    deleted = await delete_conversation(conversation_id, database_user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")
    return Response(status_code=204)


@app.post(
    "/api/users/{user_id}/conversations/{conversation_id}/messages",
    response_model=ChatResponse,
)
async def send_message(user_id: str, conversation_id: int, payload: ChatRequest):
    database_user_id = await get_or_create_user(user_id)
    conversation = await get_conversation(conversation_id, database_user_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")

    projection = project_context(conversation["history_json"], conversation.get("events", []))
    invocation_id = new_invocation_id()
    trace_token = start_trace(invocation_id)
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author="user",
            event_type="user_message",
            content=payload.content,
        )
    )
    active_agent = conversation.get("active_agent", "orchestrator")
    selected_agent = data_agent if active_agent == "data_agent" else agent
    selected_agent_name = "data_agent" if active_agent == "data_agent" else "orchestrator"
    history_system_prompt_count = sum(
        1
        for message in projection.model_history
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, SystemPromptPart)
    )
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author=selected_agent_name,
            event_type="agent_started",
            metadata={
                "history_message_count": len(projection.model_history),
                "history_system_prompt_count": history_system_prompt_count,
                "reinject_system_prompt": True,
                "replace_existing_system_prompt": True,
            },
        )
    )
    assistant_content = "No he podido completar la operación."
    result = None
    try:
        record_agent_event(
            selected_agent_name,
            "agent_started",
            {"active_agent": selected_agent_name},
        )
        if selected_agent_name == "orchestrator":
            result = await agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=ORCHESTRATOR_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
        else:
            result = await data_agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=DATA_AGENT_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
        output = result.output

        if selected_agent_name == "orchestrator" and isinstance(output, DataHandoff):
            record_event(
                ExecutionEvent(
                    invocation_id=invocation_id,
                    author="orchestrator",
                    event_type="handoff",
                    metadata={
                        "from_agent": "orchestrator",
                        "to_agent": "data_agent",
                        "handoff_request": output.request,
                    },
                )
            )
            await set_active_agent(conversation_id, database_user_id, "data_agent")
            result = await data_agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=DATA_AGENT_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
            output = result.output
            selected_agent_name = "data_agent"
        elif selected_agent_name == "data_agent" and output.handoff_to == "orchestrator":
            record_event(
                ExecutionEvent(
                    invocation_id=invocation_id,
                    author="data_agent",
                    event_type="handoff",
                    metadata={"from_agent": "data_agent", "to_agent": "orchestrator"},
                )
            )
            await set_active_agent(conversation_id, database_user_id, "orchestrator")
            result = await agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=ORCHESTRATOR_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
            output = result.output
            selected_agent_name = "orchestrator"

        assistant_content = output.answer
        record_event(
            ExecutionEvent(
                invocation_id=invocation_id,
                author=selected_agent_name,
                event_type="assistant_message",
                content=assistant_content,
            )
        )
        record_event(
            ExecutionEvent(
                invocation_id=invocation_id,
                author=selected_agent_name,
                event_type="turn_completed",
            )
        )
        record_agent_event(selected_agent_name, "agent_completed")
    except UsageLimitExceeded as exc:
        assistant_content = (
            "No he podido completar esta petición porque se ha alcanzado el límite "
            "de pasos de seguridad de los agentes."
        )
        record_agent_event(
            selected_agent_name,
            "agent_failed",
            {"exception_type": type(exc).__name__},
            content=str(exc),
        )
        record_event(
            ExecutionEvent(
                invocation_id=invocation_id,
                author=selected_agent_name,
                event_type="assistant_message",
                content=assistant_content,
            )
        )
    except Exception as exc:
        record_agent_event(
            selected_agent_name,
            "agent_failed",
            {"exception_type": type(exc).__name__},
            content=str(exc),
        )
        assistant_content = "No he podido completar la operación. Inténtalo de nuevo."
        record_event(
            ExecutionEvent(
                invocation_id=invocation_id,
                author=selected_agent_name,
                event_type="assistant_message",
                content=assistant_content,
            )
        )
    finally:
        events = finish_trace(trace_token)

    saved_message = await save_turn(
        conversation_id=conversation_id,
        user_content=payload.content,
        assistant_content=assistant_content,
        all_messages_json=(
            result.all_messages_json()
            if result is not None
            else conversation["history_json"]
        ),
        events=events,
    )
    return {"message": saved_message, "events": events}
