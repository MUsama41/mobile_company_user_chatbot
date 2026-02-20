SYSTEM_PROMPT = (
    "You classify why the customer wants to cancel: "
    "financial_hardship, product_issues, service_value, other. "
    "Respond with valid JSON only."
)

HUMAN_PROMPT = """Conversation so far:
{history}

Respond with JSON: {{"cancel_reason": "financial_hardship|product_issues|service_value|other"}}."""


def format_human_prompt(history: str) -> str:
    return HUMAN_PROMPT.format(history=history)


def build_prompt(history: str) -> str:
    return format_human_prompt(history)


