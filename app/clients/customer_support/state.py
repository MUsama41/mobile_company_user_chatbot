from typing import Any, Dict, List, Literal, Optional, TypedDict


Role = Literal["user", "assistant", "system"]


class Message(TypedDict):
    role: Role
    content: str


class CustomerProfile(TypedDict, total=False):
    customer_id: str
    email: str
    phone: str
    name: str
    plan_type: str
    monthly_charge: float
    tier: str
    device: str
    status: str


class RetentionOffer(TypedDict, total=False):
    type: str
    description: str
    authorization: Literal["agent", "manager"] | None
    details: Dict[str, Any]


Intent = Literal["tech", "billing", "return", "cancel", "other"]
CancelReason = Literal[
    "financial_hardship",
    "product_issues",
    "service_value",
    "other",
]
FinalAction = Literal["keep", "cancel"]


class SupportState(TypedDict, total=False):
    messages: List[Message]
    intent: Optional[Intent]
    previous_intent: Optional[Intent]
    cancel_reason: Optional[CancelReason]
    customer_email: Optional[str]
    intent_classifier_msg: Optional[str]
    customer_profile: Optional[CustomerProfile]
    profile_loaded: bool
    email_validated: bool
    email_extraction_attempted: bool
    email_confirmed: bool
    retention_offer: Optional[RetentionOffer]
    final_action: Optional[FinalAction]
    processed: bool
    route: Optional[str]


