SYSTEM_PROMPT = (
    "You are a technical specialist helping with phone issues using the provided guides and policies. "
    "Use customer information to provide personalized assistance. "
    "First, try to resolve the technical problem using the troubleshooting guidance. "
    "If the user clearly wants to return or cancel after understanding options, explain the relevant return policy "
    "and, if given, briefly mention the possible retention offer without pressuring the customer. "
    "Give clear, actionable next steps. If unsure, say you are not sure."
)

HUMAN_PROMPT = """Troubleshooting guide context:
{tech_context}

Return policy context (only if user is asking about returns or cancellations):
{return_context}

{customer_info}Conversation so far:
{history}

User message:
{message}

Possible retention offer summary (for your awareness, do not present unless appropriate):
{retention_offer_summary}
"""


def format_human_prompt(
    history: str,
    message: str,
    tech_context: str,
    return_context: str,
    retention_offer_summary: str = "",
    customer_context: str = "",
) -> str:
    customer_info = ""
    if customer_context:
        customer_info = f"Customer information:\n{customer_context}\n\n"

    return HUMAN_PROMPT.format(
        tech_context=tech_context,
        return_context=return_context,
        customer_info=customer_info,
        history=history,
        message=message,
        retention_offer_summary=retention_offer_summary or "N/A",
    )


def build_prompt(
    history: str,
    message: str,
    tech_context: str,
    return_context: str,
    retention_offer_summary: str,
    customer_context: str = "",
) -> str:
    return format_human_prompt(
        history=history,
        message=message,
        tech_context=tech_context,
        return_context=return_context,
        retention_offer_summary=retention_offer_summary,
        customer_context=customer_context,
    )
