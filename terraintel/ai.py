"""One small wrapper around Claude: structured answers, error handling, cost."""

import threading
from typing import Optional, Type, TypeVar

import anthropic
from pydantic import BaseModel

from .settings import api_key

T = TypeVar("T", bound=BaseModel)

# US dollars per million tokens: (input, output, cache read, cache write). Haiku's
# rates are those for prompts up to 100,000 tokens; every prompt here is far smaller.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10, 2.50),
    "claude-opus-5-6": (4.00, 20.00, 0.20, 5.00),
}


class AIUnavailable(Exception):
    """Claude cannot be used at all right now, so there is no point in trying more."""


class AIFailed(Exception):
    """This one request did not produce a usable answer."""

    def __init__(self, message: str, final: bool = False):
        super().__init__(message)
        self.final = final  # True when asking again would not help


class Claude:
    def __init__(self, key: str, model: str, **client_options):
        self.model = model
        self._client = anthropic.Anthropic(**({"api_key": key, "max_retries": 4, "timeout": 90.0} | client_options))
        self._lock = threading.Lock()
        self.requests = self.input_tokens = self.output_tokens = 0
        self.cost = 0.0

    @classmethod
    def from_settings(cls, settings) -> Optional["Claude"]:
        key = api_key("anthropic")
        return cls(key, settings.ai_model) if key and settings.ai_enabled else None

    def ask(self, answer: Type[T], system: str, prompt: str, effort: str = "low", max_tokens: int = 4000) -> T:
        """Send one prompt and return a validated instance of `answer`."""
        try:
            response = self._client.messages.parse(
                model=self.model,
                max_tokens=max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": effort},
                output_format=answer,
            )
        except anthropic.AuthenticationError:
            raise AIUnavailable("the Anthropic API key was rejected") from None
        except anthropic.PermissionDeniedError:
            raise AIUnavailable("the Anthropic API key may not use this model") from None
        except anthropic.NotFoundError:
            raise AIUnavailable(f"the model {self.model} is not available") from None
        except anthropic.BadRequestError as error:
            if "credit balance" in str(error).lower():
                raise AIUnavailable("the Anthropic account is out of credits") from None
            raise AIFailed(f"request refused: {error.message}"[:280], final=True) from None
        except anthropic.RateLimitError:
            raise AIFailed("Claude's rate limit was reached") from None
        except anthropic.APIStatusError as error:
            raise AIFailed(f"Claude returned an error ({error.status_code})") from None
        except anthropic.APIConnectionError:
            raise AIFailed("could not reach Claude") from None
        except ValueError:  # cut-off or malformed JSON, from pydantic or json
            raise AIFailed("Claude's answer was incomplete") from None

        self._count(response.usage)
        if response.stop_reason == "refusal":
            raise AIFailed("Claude declined this text", final=True)
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise AIFailed(f"Claude stopped early ({response.stop_reason})")
        return response.parsed_output

    def _count(self, usage) -> None:
        cached, written = usage.cache_read_input_tokens or 0, usage.cache_creation_input_tokens or 0
        price = PRICES.get(self.model, (0, 0, 0, 0))
        amounts = (usage.input_tokens, usage.output_tokens, cached, written)
        with self._lock:
            self.requests += 1
            self.input_tokens += usage.input_tokens + cached + written
            self.output_tokens += usage.output_tokens
            self.cost += sum(n * p for n, p in zip(amounts, price)) / 1_000_000

    def usage(self) -> dict:
        return {"model": self.model, "requests": self.requests, "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "cost_usd": round(self.cost, 4)}
