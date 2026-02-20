from langchain_core.prompts import ChatPromptTemplate


def create_prompt(system_prompt: str, human_prompt: str) -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            ("user", human_prompt),
        ]
    )

