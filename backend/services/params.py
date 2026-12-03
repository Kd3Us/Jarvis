import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ParamLimits:
    """Bounds and default values of the generation settings.

    These values will come from Settings (JAR-09); here they have sensible
    defaults so that the module works on its own.
    """
    default_temperature: float = 0.7
    min_temperature: float = 0.0
    max_temperature: float = 2.0
    default_max_tokens: int = 1024
    min_max_tokens: int = 1
    max_max_tokens: int = 4096


def _clamp(value: float, low: float, high: float) -> float:
    """Bring ``value`` back between ``low`` and ``high``."""
    return max(low, min(value, high))


# Default bounds, created only once (and not in the function signature)
DEFAULT_LIMITS = ParamLimits()


def _is_number(value: Any) -> bool:
    """True for finite int and float, false for bool, inf, nan and huge integers."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # integer too large for a float, e.g. 10**400
        return False


@dataclass(frozen=True)
class GenerationParams:
    """Settings of one LLM request, always within the bounds.

    Empty request: default values.

    >>> GenerationParams.from_request(None)
    GenerationParams(temperature=0.7, max_tokens=1024)
    >>> GenerationParams.from_request({})
    GenerationParams(temperature=0.7, max_tokens=1024)

    Out-of-bounds values: brought back to the bounds.

    >>> GenerationParams.from_request({"temperature": 5, "max_tokens": 999999})
    GenerationParams(temperature=2.0, max_tokens=4096)
    >>> GenerationParams.from_request({"temperature": -1, "max_tokens": 0})
    GenerationParams(temperature=0.0, max_tokens=1)

    Valid values: kept as they are.

    >>> GenerationParams.from_request({"temperature": 0.2, "max_tokens": 300})
    GenerationParams(temperature=0.2, max_tokens=300)

    Invalid values (text, boolean): default value.

    >>> GenerationParams.from_request({"temperature": "chaud", "max_tokens": True})
    GenerationParams(temperature=0.7, max_tokens=1024)
    >>> GenerationParams.from_request({"max_tokens": float("inf")}).max_tokens
    1024
    >>> GenerationParams.from_request({"max_tokens": 10**400}).max_tokens
    1024

    Custom bounds (for example coming from Settings):

    >>> petites = ParamLimits(max_max_tokens=200)
    >>> GenerationParams.from_request({"max_tokens": 500}, petites).max_tokens
    200
    """
    temperature: float
    max_tokens: int

    @classmethod
    def from_request(
        cls,
        request: dict[str, Any] | None,
        limits: ParamLimits = DEFAULT_LIMITS,
    ) -> "GenerationParams":
        """Build the settings from the request, bounded by ``limits``."""
        request = request or {}

        temperature = request.get("temperature")
        if _is_number(temperature):
            temperature = _clamp(
                float(temperature), limits.min_temperature, limits.max_temperature
            )
        else:
            temperature = limits.default_temperature

        max_tokens = request.get("max_tokens")
        if _is_number(max_tokens):
            max_tokens = _clamp(
                int(max_tokens), limits.min_max_tokens, limits.max_max_tokens
            )
        else:
            max_tokens = limits.default_max_tokens

        return cls(temperature=temperature, max_tokens=max_tokens)

    def as_api_kwargs(self) -> dict[str, float | int]:
        """Parameters ready to pass to client.chat.completions.create(...).

        >>> GenerationParams(temperature=0.2, max_tokens=300).as_api_kwargs()
        {'temperature': 0.2, 'max_tokens': 300}
        """
        return {"temperature": self.temperature, "max_tokens": self.max_tokens}
