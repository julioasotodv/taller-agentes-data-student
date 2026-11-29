from datetime import datetime

from pydantic import BaseModel, Field

from .execution.events import ExecutionEvent


class ConversationSummary(BaseModel):
    id: int
    title: str
    updated_at: datetime | str


class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    content_html: str
    created_at: datetime | str


class ConversationResponse(BaseModel):
    id: int
    title: str
    active_agent: str
    messages: list[MessageResponse]
    events: list[ExecutionEvent] = Field(default_factory=list)


class CreateConversationRequest(BaseModel):
    title: str = Field(default="Nueva conversación", min_length=1, max_length=120)


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    message: MessageResponse
    events: list[ExecutionEvent] = Field(default_factory=list)
