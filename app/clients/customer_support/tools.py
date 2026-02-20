import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.tools import StructuredTool

from app.clients.customer_support.state import CustomerProfile, Message, RetentionOffer, SupportState


BASE_DIR = Path(__file__).resolve().parents[3]
KB_DIR = BASE_DIR / "knowledge_base"


_tech_store: Tuple[List[str], Dict[str, float]] | None = None
_return_store: Tuple[List[str], Dict[str, float]] | None = None
_benefits_store: Tuple[List[str], Dict[str, float]] | None = None


def _normalize_text(text: str) -> str:
    return text.lower()


def _extract_keywords(text: str) -> List[str]:
    stop_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "as", "is", "was", "are", "were", "been",
        "be", "have", "has", "had", "do", "does", "did", "will", "would",
        "should", "could", "may", "might", "must", "can", "this", "that",
        "these", "those", "i", "you", "he", "she", "it", "we", "they", "what",
        "which", "who", "when", "where", "why", "how", "all", "each", "every",
    }
    words = re.findall(r"\b\w+\b", _normalize_text(text))
    return [w for w in words if w not in stop_words and len(w) > 2]


def _chunk(text: str, size: int = 512, overlap: int = 64) -> List[str]:
    words = text.split()
    chunks: List[str] = []
    i = 0
    while i < len(words):
        chunk_words = words[i : i + size]
        chunks.append(" ".join(chunk_words))
        i += size - overlap
    return chunks


def _build_store(path: Path) -> Tuple[List[str], Dict[str, float]]:
    text = path.read_text(encoding="utf-8")
    chunks = _chunk(text)
    
    return chunks, {}


def _calculate_relevance(chunk: str, query: str) -> float:
    chunk_keywords = set(_extract_keywords(chunk))
    query_keywords = set(_extract_keywords(query))
    
    if not query_keywords:
        return 0.0
    
    intersection = len(chunk_keywords & query_keywords)
    union = len(chunk_keywords | query_keywords)
    jaccard = intersection / union if union > 0 else 0.0
    
    query_lower = _normalize_text(query)
    chunk_lower = _normalize_text(chunk)
    phrase_bonus = 0.2 if query_lower in chunk_lower else 0.0
    
    return jaccard + phrase_bonus


def _retrieve(store: Tuple[List[str], Dict[str, float]], query: str, k: int = 4) -> str:
    chunks, _keyword_index = store
    
    scores = [(i, _calculate_relevance(chunk, query)) for i, chunk in enumerate(chunks)]
    
    scores.sort(key=lambda x: x[1], reverse=True)
    
    selected_indices = [i for i, _ in scores[:k] if scores[0][1] > 0]
    
    if not selected_indices:
        selected_indices = [0] if chunks else []
    
    selected = [chunks[i] for i in selected_indices[:k]]
    return "\n\n".join(selected)


def _get_store(name: str) -> Tuple[List[str], Dict[str, float]]:
    global _tech_store, _return_store, _benefits_store
    if name == "tech":
        if _tech_store is None:
            _tech_store = _build_store(KB_DIR / "troubleshooting_guide.md")
        return _tech_store
    if name == "return":
        if _return_store is None:
            _return_store = _build_store(KB_DIR / "return_policy.md")
        return _return_store
    if name == "benefits":
        if _benefits_store is None:
            _benefits_store = _build_store(KB_DIR / "care_plus_benefits.md")
        return _benefits_store
    raise ValueError("unknown store")


def retrieve_tech_context(question: str) -> str:
    return _retrieve(_get_store("tech"), question)


def retrieve_return_context(question: str) -> str:
    return _retrieve(_get_store("return"), question)


def retrieve_benefits_context(question: str) -> str:
    return _retrieve(_get_store("benefits"), question)


def extract_email_from_messages(messages: List[Message]) -> Optional[str]:
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    
    for message in reversed(messages):
        if message.get("role") == "user":
            content = message.get("content", "")
            matches = re.findall(email_pattern, content)
            if matches:
                return matches[0].lower().strip()
    
    return None


def get_customer_data(email: str) -> CustomerProfile | None:
    path = KB_DIR / "customers.csv"
    with path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("email") == email:
                profile: CustomerProfile = {
                    "customer_id": row.get("customer_id", ""),
                    "email": row.get("email", ""),
                    "phone": row.get("phone", ""),
                    "name": row.get("name", ""),
                    "plan_type": row.get("plan_type", ""),
                    "monthly_charge": float(row.get("monthly_charge", "0") or 0),
                    "tier": row.get("tier", ""),
                    "device": row.get("device", ""),
                    "status": row.get("status", ""),
                }
                return profile
    return None


def _calculate_retention_offer_impl(state: SupportState) -> RetentionOffer | None:
    path = KB_DIR / "retention_rules.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    reason = state.get("cancel_reason")
    profile = state.get("customer_profile") or {}
    tier = str(profile.get("tier", "")).lower() or "regular_customers"
    plan_type = str(profile.get("plan_type", "")).lower() or ""
    
    if reason not in data:
        return None
    rules: Dict[str, Any] = data[reason]
    
    if reason == "service_value":
        if "care_plus_premium" in plan_type or "premium" in plan_type:
            key = "care_plus_premium"
        elif "care_plus_basic" in plan_type or "basic" in plan_type:
            key = "care_plus_premium"
        else:
            key = "care_plus_premium"
    else:
        if tier.startswith("premium"):
            key = "premium_customers"
        elif tier.startswith("new"):
            key = "new_customers"
        else:
            key = "regular_customers"
    
    options = rules.get(key) or []
    if not options:
        return None
    raw = options[0]
    details = {k: v for k, v in raw.items() if k not in {"type", "description", "authorization"}}
    offer: RetentionOffer = {
        "type": raw.get("type", ""),
        "description": raw.get("description", ""),
        "authorization": raw.get("authorization"),
        "details": details,
    }
    return offer


def create_retention_offer_tool(state: SupportState):
    def _calculate_retention_offer_func(cancel_reason: str, tier: str) -> dict:
        result = _calculate_retention_offer_impl(state)
        if result is None:
            return {"error": "No retention offer available for this customer"}
        return {
            "type": result.get("type", ""),
            "description": result.get("description", ""),
            "authorization": result.get("authorization"),
            "details": result.get("details", {}),
        }
    
    return StructuredTool.from_function(
        func=_calculate_retention_offer_func,
        name="calculate_retention_offer",
        description="Calculate a retention offer based on the customer's cancel reason and tier. Returns the best available offer for the customer. Use this tool when you need to determine what retention offer to present to the customer.",
    )


def calculate_retention_offer(state: SupportState) -> RetentionOffer | None:
    return _calculate_retention_offer_impl(state)


def get_billing_retention_offer(state: SupportState) -> RetentionOffer | None:
    temp_state = dict(state)
    if not temp_state.get("cancel_reason"):
        temp_state["cancel_reason"] = "service_value"
    return _calculate_retention_offer_impl(temp_state)


def update_customer_status(state: SupportState) -> SupportState:
    new_state = dict(state)
    new_state["processed"] = True
    return new_state


