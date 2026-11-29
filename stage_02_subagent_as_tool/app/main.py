from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .agents.orchestrator_agent import agent
from .database import initialise_database
from .models import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    ConversationSummary,
    CreateConversationRequest,
)
from .repositories import (
    create_conversation,
    decode_history,
    delete_conversation,
    get_conversation,
    get_or_create_user,
    list_conversations,
    save_turn,
)
from .execution.trace import finish_trace, start_trace

BASE_DIR = Path(__file__).resolve().parent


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

    history = decode_history(conversation["history_json"])
    trace_token = start_trace()
    try:
        result = await agent.run(payload.content, message_history=history)
    finally:
        events = finish_trace(trace_token)

    saved_message = await save_turn(
        conversation_id=conversation_id,
        user_content=payload.content,
        assistant_content=result.output,
        all_messages_json=result.all_messages_json(),
    )
    return {"message": saved_message, "events": events}
