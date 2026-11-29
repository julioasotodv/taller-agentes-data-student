from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic_ai import UsageLimits
from pydantic_ai.capabilities import ReinjectSystemPrompt
from pydantic_ai.messages import ModelRequest, SystemPromptPart

from .agents.orchestrator_agent import DataHandoff, agent
from .agents.data_agent import data_agent
from .agents.guardrail_agent import guardrail_agent, GuardrailDecision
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
    record_llm_request,
    record_llm_response,
    start_trace,
    get_agent_system_prompt,
)
from .execution.trace_store import get_trace, list_traces
from .tools.allanamientos import initialise_duckdb

DATA_AGENT_USAGE_LIMITS = UsageLimits(request_limit=12, tool_calls_limit=20)
ORCHESTRATOR_USAGE_LIMITS = UsageLimits(request_limit=10, tool_calls_limit=3)
GUARDRAIL_USAGE_LIMITS = UsageLimits(request_limit=2, tool_calls_limit=0)

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    await initialise_database()
    initialise_duckdb()
    yield


app = FastAPI(title="Chatbot básico - Taller de agentes", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/health")
async def health():
    return {"status": "ok"}


async def run_final_guardrail(
    user_input: str,
    candidate_content: str,
) -> GuardrailDecision:
    """Evalúa una respuesta candidata antes de mostrarla al usuario."""
    # TODO del taller:
    # construye el prompt del guardarraíl, ejecuta guardrail_agent y devuelve
    # su salida estructurada. La integración debe bloquear la respuesta
    # candidata cuando allow sea falso.
    raise NotImplementedError("Ejercicio pendiente: implementar run_final_guardrail")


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
            metadata={"conversation_id": conversation_id, "user_key": user_id},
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
    try:
        record_agent_event(
            selected_agent_name,
            "agent_started",
            {"active_agent": selected_agent_name},
        )
        if selected_agent_name == "orchestrator":
            record_llm_request(
                selected_agent_name,
                payload.content,
                projection.model_history,
                system_prompt=await get_agent_system_prompt(
                    selected_agent,
                    payload.content,
                    projection.model_history,
                ),
            )
            result = await agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=ORCHESTRATOR_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
        else:
            record_llm_request(
                selected_agent_name,
                payload.content,
                projection.model_history,
                system_prompt=await get_agent_system_prompt(
                    selected_agent,
                    payload.content,
                    projection.model_history,
                ),
            )
            result = await data_agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=DATA_AGENT_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
        record_llm_response(selected_agent_name, result)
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
            record_llm_request(
                "data_agent",
                payload.content,
                projection.model_history,
                system_prompt=await get_agent_system_prompt(
                    data_agent,
                    payload.content,
                    projection.model_history,
                ),
            )
            result = await data_agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=DATA_AGENT_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
            record_llm_response("data_agent", result)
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
            record_llm_request(
                "orchestrator",
                payload.content,
                projection.model_history,
                system_prompt=await get_agent_system_prompt(
                    agent,
                    payload.content,
                    projection.model_history,
                ),
            )
            result = await agent.run(
                payload.content,
                message_history=projection.model_history,
                usage_limits=ORCHESTRATOR_USAGE_LIMITS,
                capabilities=[ReinjectSystemPrompt(replace_existing=True)],
            )
            record_llm_response("orchestrator", result)
            output = result.output
            selected_agent_name = "orchestrator"

        candidate_content = output.answer
        # TODO del taller:
        # la respuesta candidata debe pasar por final_guardrail antes de
        # persistirse o mostrarse. Conserva los eventos guardrail_started,
        # guardrail_decision y la respuesta segura cuando allow sea falso.
        guardrail_decision = await run_final_guardrail(
            payload.content,
            candidate_content,
        )
        record_event(
            ExecutionEvent(
                invocation_id=invocation_id,
                author="final_guardrail",
                event_type="guardrail_started",
                metadata={"candidate_length": len(candidate_content)},
            )
        )
        assistant_content = (
            candidate_content
            if guardrail_decision.allow
            else guardrail_decision.safe_response
        )
        record_event(
            ExecutionEvent(
                invocation_id=invocation_id,
                author="final_guardrail",
                event_type="guardrail_decision",
                content=guardrail_decision.reason,
                metadata={
                    "allow": guardrail_decision.allow,
                    "candidate": candidate_content,
                    "final_response": assistant_content,
                    "candidate_length": len(candidate_content),
                    "safe_response_length": len(assistant_content),
                },
            )
        )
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
    except Exception as exc:
        record_agent_event(
            selected_agent_name,
            "agent_failed",
            {"exception_type": type(exc).__name__},
            content=str(exc),
        )
        raise
    finally:
        events = finish_trace(trace_token)

    saved_message = await save_turn(
        conversation_id=conversation_id,
        user_content=payload.content,
        assistant_content=assistant_content,
        all_messages_json=result.all_messages_json(),
        events=events,
    )
    return {"message": saved_message, "events": events}


@app.get("/api/users/{user_id}/traces")
async def traces(user_id: str):
    return list_traces(user_id)


@app.get("/api/users/{user_id}/traces/{invocation_id}")
async def trace(user_id: str, invocation_id: str):
    result = get_trace(invocation_id, user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Traza no encontrada")
    return result
