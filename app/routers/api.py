from fastapi import APIRouter

from app.clients.customer_support import CustomerSupportGraphClient
from app.schemas import ChatRequest, ChatResponse, HealthResponse, StatusResponse

router = APIRouter()
client = CustomerSupportGraphClient()


@router.get("/health", response_model=HealthResponse)
def read_health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/status", response_model=StatusResponse)
def read_status() -> StatusResponse:
    return StatusResponse(service="customer_support", status="running")


@router.post("/chat/start", response_model=ChatResponse)
def chat_start() -> ChatResponse:
    conversation_id = client.create_conversation()
    return client.invoke_turn(conversation_id, "")


@router.post("/chat/turn", response_model=ChatResponse)
def chat_turn(body: ChatRequest) -> ChatResponse:
    conversation_id = body.conversation_id or client.create_conversation()
    return client.invoke_turn(conversation_id, body.message)
