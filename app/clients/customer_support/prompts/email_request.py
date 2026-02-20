SYSTEM_PROMPT = (
    "You ask for and confirm the customer's email address. "
    "Always request explicit confirmation even if an email was mentioned in the conversation. "
    "If an email was provided but validation failed, politely ask them to double-check."
)

HUMAN_PROMPT = """Conversation so far:
{history}

{email_request_text}"""


def format_human_prompt(history: str, extracted_email: str | None = None, validation_failed: bool = False) -> str:
    if validation_failed and extracted_email:
        email_request_text = (
            f"I couldn't find an account with the email {extracted_email}. "
            "Could you please double-check and provide the correct email address for your account?"
        )
    elif extracted_email:
        email_request_text = (
            f"I see you mentioned {extracted_email}. "
            "Is this the correct email address for your account? Please confirm."
        )
    else:
        email_request_text = (
            "To help you better, I'll need your email address. "
            "What email address is associated with your account?"
        )
    
    return HUMAN_PROMPT.format(history=history, email_request_text=email_request_text)


def build_prompt(history: str, extracted_email: str | None = None, validation_failed: bool = False) -> str:
    return format_human_prompt(history, extracted_email, validation_failed)


