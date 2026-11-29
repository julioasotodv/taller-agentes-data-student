from datetime import datetime

from pydantic import BaseModel, Field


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
    messages: list[MessageResponse]


class CreateConversationRequest(BaseModel):
    title: str = Field(default="Nueva conversación", min_length=1, max_length=120)


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    message: MessageResponse
    events: list[dict[str, str]] = []
