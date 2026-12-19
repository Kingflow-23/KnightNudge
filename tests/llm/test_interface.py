"""Test validation of the provider-neutral language-model contract."""

import pytest

from src.llm.interface import LLMMessage, LLMRequest


def test_llm_request_accepts_valid_configuration():
    request = LLMRequest(
        model="local-model",
        messages=(LLMMessage(role="user", content="Position context"),),
        max_tokens=50,
    )

    assert request.model == "local-model"


def test_llm_request_rejects_missing_model():
    with pytest.raises(ValueError):
        LLMRequest(model="", messages=())
