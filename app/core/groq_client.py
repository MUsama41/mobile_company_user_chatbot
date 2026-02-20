import os
from typing import Any, Dict, List, Optional

from groq import Groq


class GroqClient:
    def __init__(self, model: str | None = None) -> None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY not set")
        self._client = Groq(api_key=api_key)
        self._model = model or os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.1,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> str:
        import time
        import groq

        kwargs: Dict[str, Any] = {}
        if response_format is not None:
            kwargs["response_format"] = response_format
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                resp = self._client.chat.completions.create(
                    model=self._model,
                    messages=messages,
                    temperature=temperature,
                    **kwargs,
                )
                return resp.choices[0].message.content or ""
            except groq.RateLimitError as e:
                if attempt == max_retries - 1:
                    raise
                time.sleep(2)
            except Exception:
                if attempt == max_retries - 1:
                    raise
                time.sleep(1)
        return ""


groq_client: GroqClient | None = None


def get_groq_client() -> GroqClient:
    global groq_client
    if groq_client is None:
        groq_client = GroqClient()
    return groq_client
