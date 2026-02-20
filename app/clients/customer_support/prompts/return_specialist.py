SYSTEM_PROMPT = (
    "You explain and apply the device return policy. "
    "Use customer tier information to apply the correct return policy. "
    "If the user shifts to cancellation, mention it."
)

HUMAN_PROMPT = """Return policy context:
{context}

{customer_info}{tier_instruction}Conversation so far:
{history}

User message:
{message}

Explain what returns are possible based on the customer's tier."""


def format_human_prompt(history: str, message: str, context: str, customer_context: str = "") -> str:
    customer_info = ""
    tier_instruction = ""
    if customer_context:
        customer_info = f"Customer information:\n{customer_context}\n\n"
        tier_instruction = "Apply the return policy based on the customer's tier.\n\n"
    
    return HUMAN_PROMPT.format(
        context=context,
        customer_info=customer_info,
        tier_instruction=tier_instruction,
        history=history,
        message=message
    )


def build_prompt(history: str, message: str, context: str, customer_context: str = "") -> str:
    return format_human_prompt(history, message, context, customer_context)


