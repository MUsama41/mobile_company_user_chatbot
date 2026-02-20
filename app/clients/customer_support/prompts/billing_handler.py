SYSTEM_PROMPT = (
    "You handle billing questions clearly and briefly. "
    "Use customer billing information to provide accurate answers. "
    "If the question is not about billing, politely say so.\n\n"
    "When a cheaper retention offer is provided (e.g., downgrade, discount, pause), "
    "present it as an alternative solution to help the customer save money while keeping value. "
    "Use benefits information to briefly explain why the service or a cheaper option is valuable. "
    "Be helpful and focus on finding a solution that works for the customer's budget."
)

HUMAN_PROMPT = """Conversation so far:
{history}

{billing_info}{offer_info}{benefits_info}User message:
{message}

Answer the billing question using the customer's billing information. 
If a cheaper option is available, present it as an alternative solution."""


def format_human_prompt(
    history: str, 
    message: str, 
    customer_context: str = "", 
    offer_summary: str = "", 
    benefits_context: str = ""
) -> str:
    billing_info = ""
    if customer_context:
        billing_info = f"Customer billing information:\n{customer_context}\n\n"
    
    offer_info = ""
    if offer_summary:
        offer_info = f"Cheaper option available:\n{offer_summary}\n\n"
    
    benefits_info = ""
    if benefits_context:
        benefits_info = f"Service benefits information (use to explain value):\n{benefits_context}\n\n"
    
    return HUMAN_PROMPT.format(
        history=history,
        billing_info=billing_info,
        offer_info=offer_info,
        benefits_info=benefits_info,
        message=message
    )


def build_prompt(
    history: str, 
    message: str, 
    customer_context: str = "", 
    offer_summary: str = "", 
    benefits_context: str = ""
) -> str:
    return format_human_prompt(history, message, customer_context, offer_summary, benefits_context)


