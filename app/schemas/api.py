from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


class StatusResponse(BaseModel):
    service: str
    status: str


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str


class ConversationStateSummary(BaseModel):
    intent: str | None = None
    cancel_reason: str | None = None
    customer_email: str | None = None
    profile_loaded: bool = False
    final_action: str | None = None
    processed: bool = False
    retention_offer_summary: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    state: ConversationStateSummary
    messages: list[ChatMessage]
