SYSTEM_PROMPT = (
    "You confirm the final action and explain next steps. "
    "Be clear and concise in one short paragraph."
)

HUMAN_PROMPT = """Final action: {final_action}.

Conversation so far:
{history}

Confirm what will happen next."""


def format_human_prompt(history: str, final_action: str) -> str:
    return HUMAN_PROMPT.format(history=history, final_action=final_action)


def build_prompt(history: str, final_action: str) -> str:
    return format_human_prompt(history, final_action)


