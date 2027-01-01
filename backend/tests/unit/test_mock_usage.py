"""Mock provider reports deterministic fake token usage."""

from __future__ import annotations

from langchain_core.messages import HumanMessage

from multiagent_os.llm.providers.mock import MockChatModel, mock_token_usage


def test_mock_usage_is_deterministic_for_the_same_prompt() -> None:
    model = MockChatModel(model_id="mock-extract-v1")
    messages = [HumanMessage(content="please extract fields")]
    first = model.invoke(messages)
    second = model.invoke(messages)
    expected = mock_token_usage(messages, str(first.content))
    assert first.response_metadata["token_usage"]["input_tokens"] == expected[0]
    assert first.response_metadata["token_usage"]["output_tokens"] == expected[1]
    assert first.response_metadata["token_usage"] == second.response_metadata["token_usage"]
    assert expected[0] >= 1
    assert expected[1] >= 1
