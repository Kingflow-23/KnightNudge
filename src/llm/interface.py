"""Provider-neutral language-model contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ProviderError(RuntimeError):
    """Raised when an LLM provider cannot complete a request."""


@dataclass(frozen=True)
class LLMMessage:
    """One role/content pair sent to a provider."""

    role: str
    content: str


@dataclass(frozen=True)
class LLMRequest:
    """A provider-neutral generation request."""

    model: str
    messages: tuple[LLMMessage, ...]
    temperature: float = 0.2
    max_tokens: int | None = None

    def __post_init__(self) -> None:
        """Validate model and generation parameters."""
        if not self.model.strip():
            raise ValueError("An LLM model name is required.")
        if not 0 <= self.temperature <= 2:
            raise ValueError("LLM temperature must be between zero and two.")
        if self.max_tokens is not None and self.max_tokens < 1:
            raise ValueError("max_tokens must be positive when provided.")


@dataclass(frozen=True)
class LLMResponse:
    """A provider-neutral generation response."""

    content: str
    model: str
    provider: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(Protocol):
    """Contract for provider-specific text generation."""

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a response without defining application-specific prompts."""
