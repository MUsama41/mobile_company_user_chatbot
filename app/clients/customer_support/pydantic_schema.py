from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from app.clients.customer_support.state import CancelReason, Intent


class ChatMessage(BaseModel):
    role: str
    content: str


class CustomerProfileModel(BaseModel):
    customer_id: str
    email: str
    phone: str
    name: str
    plan_type: str
    monthly_charge: float
    tier: str
    device: str
    status: str


class RetentionOfferModel(BaseModel):
    type: str
    description: str
    authorization: Optional[str] = None
    details: Dict[str, Any] = {}


class ConversationStateSummary(BaseModel):
    intent: Optional[str] = None
    cancel_reason: Optional[str] = None
    customer_email: Optional[str] = None
    customer_profile: Optional[CustomerProfileModel] = None
    profile_loaded: bool = False
    retention_offer: Optional[RetentionOfferModel] = None
    final_action: Optional[str] = None
    processed: bool = False


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    state: ConversationStateSummary
    messages: List[ChatMessage]

class IntentEmailSchema(BaseModel):
    intent: Intent
    email: str | None = None
    email_provided: bool = False
    intent_classifier_msg: str | None = None


class CancelReasonSchema(BaseModel):
    cancel_reason: CancelReason
