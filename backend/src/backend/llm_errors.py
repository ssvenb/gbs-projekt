"""Public LLM failure message and transport exceptions at the LLM boundary."""

import httpx
from openai import APIConnectionError, InternalServerError

LLM_FAILURE_MESSAGE = "Der KI-Dienst ist derzeit nicht verfügbar. Bitte versuche es später erneut."
LLM_TRANSPORT_ERRORS = (APIConnectionError, InternalServerError, httpx.RequestError, ConnectionError, TimeoutError)


class LLMUnavailableError(Exception):
    pass
