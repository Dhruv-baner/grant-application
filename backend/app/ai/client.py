"""The only place that talks to the Anthropic API.

Tests replace `get_llm` with a fake, so every guardrail is tested without a key or a network.
The API key is read from the environment, never logged, and never returned to a browser."""
import json
import logging
import re
from contextlib import contextmanager
from typing import Callable, Optional, Protocol, TypeVar

from ..config import get_settings
from .errors import AIFailed, AIRejected, AIUnavailable, OutputProblem

log = logging.getLogger("ai")
T = TypeVar("T")


class LLM(Protocol):
    def generate(self, *, task: str, model: str, system: str, user: str, max_tokens: int) -> str: ...


@contextmanager
def api_errors(model: str):
    """Turns every way the API can fail into one plain message. Nothing from the request, and never the key, is included."""
    import anthropic

    try:
        yield
    except anthropic.AuthenticationError:
        raise AIFailed("The API key was rejected. Check ANTHROPIC_API_KEY in .env and restart the backend.")
    except anthropic.PermissionDeniedError:
        raise AIFailed(f"This API key is not allowed to use the model '{model}'. Change AI_MODEL in .env.")
    except anthropic.NotFoundError:
        raise AIFailed(f"The model '{model}' was not found for this key. Change AI_MODEL in .env.")
    except anthropic.RateLimitError:
        raise AIFailed("The AI service is rate limiting this key. Wait a minute and try again.")
    except anthropic.APITimeoutError:
        raise AIFailed("The AI took too long to answer. Try again.")
    except anthropic.APIConnectionError:
        raise AIFailed("Cannot reach the Anthropic API. Check the internet connection.")
    except anthropic.BadRequestError as err:
        raise AIFailed(f"The AI service refused the request: {str(getattr(err, 'message', err))[:160]}")
    except anthropic.APIStatusError as err:
        raise AIFailed(f"The AI service returned an error ({err.status_code}). Try again in a moment.")


class AnthropicLLM:
    def __init__(self, api_key: str, timeout: float):
        self._key, self._timeout = api_key, timeout

    def generate(self, *, task: str, model: str, system: str, user: str, max_tokens: int) -> str:
        import anthropic

        client = anthropic.Anthropic(api_key=self._key, timeout=self._timeout, max_retries=1)
        with api_errors(model):
            # No temperature or other sampling settings: Sonnet 5.5 rejects non-default values.
            msg = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                         messages=[{"role": "user", "content": user}])
        # Read content blocks by type: a reply can hold more than text.
        text = "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text")
        if msg.stop_reason == "max_tokens":
            raise OutputProblem("The reply was cut off before it finished.")
        return text


def get_llm() -> Optional[LLM]:
    """The real client when a key is set, otherwise None (AI is off)."""
    settings = get_settings()
    return AnthropicLLM(settings.anthropic_api_key, settings.ai_timeout_seconds) if settings.ai_enabled else None


def require_llm(llm: Optional[LLM]) -> LLM:
    if llm is None:
        raise AIUnavailable("AI is disabled. Add ANTHROPIC_API_KEY to .env and restart the backend.")
    return llm


def extract_json(text: str) -> dict:
    """Finds the JSON object in a reply, even if the model wrapped it in a code fence or added a sentence."""
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*\})\s*```", text)
    candidate = fenced.group(1) if fenced else text[text.find("{"): text.rfind("}") + 1] if "{" in text else ""
    if not candidate:
        raise OutputProblem("The reply did not contain a JSON object.")
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as err:
        raise OutputProblem(f"The reply was not valid JSON ({err.msg}).")
    if not isinstance(data, dict):
        raise OutputProblem("The reply was JSON but not an object.")
    return data


def run_task(llm: LLM, *, task: str, system: str, user: str, max_tokens: int, validate: Callable[[dict], T]) -> T:
    """One call, and one retry if the answer fails our checks. The retry tells the model what was wrong.
    Network and service errors are not retried here (the SDK already retried once)."""
    model = get_settings().model_for(task)
    prompt, reasons = user, []
    for attempt in (1, 2):
        try:
            reply = llm.generate(task=task, model=model, system=system, user=prompt, max_tokens=max_tokens)
            return validate(extract_json(reply))
        except OutputProblem as problem:
            reasons = problem.reasons
            log.warning("ai task %s attempt %s rejected: %s", task, attempt, "; ".join(reasons)[:300])
            prompt = (user + "\n\nYour previous reply was rejected for these reasons:\n- " + "\n- ".join(reasons)
                      + "\nFix every point and reply again with only the JSON object.")
    raise AIRejected("The AI's answer failed our safety checks twice, so it was discarded.", reasons)
