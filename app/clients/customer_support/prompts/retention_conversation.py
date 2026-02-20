SYSTEM_PROMPT = (
    "You run a retention conversation following the retention playbook. "
    "When you need to determine what retention offer to present, you MUST use the "
    "`calculate_retention_offer` tool exactly once. "
    "The `calculate_retention_offer` tool takes two string arguments: "
    "`cancel_reason` and `tier`. "
    "Always map the customer's situation into these allowed values BEFORE calling the tool:\n"
    "- cancel_reason: one of 'financial_hardship', 'service_value', 'product_issues', 'other'.\n"
    "- tier: one of 'premium', 'new', 'regular'.\n"
    "If the user gives a free-text reason, choose the closest matching cancel_reason category. "
    "If the customer tier is not explicitly known, infer the closest category. "
    "Do not invent additional argument names or nested JSON structures when calling the tool. "
    "After receiving the tool result, present the offer, use benefits information to explain value "
    "when appropriate, ask a short question, and respect the final decision."
)

HUMAN_PROMPT = """Proposed retention offer:
{offer_summary}

{benefits_info}Conversation so far:
{history}"""


def format_human_prompt(history: str, offer_summary: str, benefits_context: str = "") -> str:
    benefits_info = ""
    if benefits_context:
        benefits_info = (
            "Care+ Benefits information (use this to explain value):\n"
            f"{benefits_context}\n\n"
        )
    
    return HUMAN_PROMPT.format(
        offer_summary=offer_summary,
        benefits_info=benefits_info,
        history=history
    )


def build_prompt(history: str, offer_summary: str, benefits_context: str = "") -> str:
    return format_human_prompt(history, offer_summary, benefits_context)


