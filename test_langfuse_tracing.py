import json
from types import SimpleNamespace

import bot


class FakeObservation:
    def __init__(self, client, params):
        self.client = client
        self.params = params
        self.parent = client.stack[-1] if client.stack else None
        self.updates = []
        client.observations.append(self)

    def __enter__(self):
        self.client.stack.append(self)
        return self

    def __exit__(self, *_):
        self.client.stack.pop()

    def update(self, **kwargs):
        self.updates.append(kwargs)


class FakeLangfuse:
    def __init__(self):
        self.observations = []
        self.stack = []

    def start_as_current_observation(self, **kwargs):
        return FakeObservation(self, kwargs)

    def flush(self):
        pass


def model_response(content, stop_reason):
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=12, output_tokens=7),
    )


def test_chat_creates_redacted_nested_trace(monkeypatch):
    langfuse = FakeLangfuse()
    propagated_session_ids = []
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public-test-key")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret-test-key")
    monkeypatch.setattr(bot, "get_client", lambda: langfuse)

    def fake_propagate_attributes(*, session_id):
        propagated_session_ids.append(session_id)
        return bot.nullcontext()

    monkeypatch.setattr(bot, "propagate_attributes", fake_propagate_attributes)

    private_marker = "customer-private-marker-9281"
    responses = iter(
        [
            model_response(
                [
                    SimpleNamespace(
                        type="tool_use",
                        id="tool-call-1",
                        name="raise_complaint",
                        input={"text": private_marker},
                    )
                ],
                "tool_use",
            ),
            model_response(
                [
                    SimpleNamespace(
                        type="text",
                        text=json.dumps(
                            {
                                "conflicting_figures": [],
                                "direct_answer": "not_applicable",
                                "answer": "Your complaint has been recorded.",
                                "source_files": [],
                                "confident": True,
                            }
                        ),
                    )
                ],
                "end_turn",
            ),
        ]
    )
    monkeypatch.setattr(bot.client.messages, "create", lambda **_: next(responses))
    monkeypatch.setitem(bot.TOOLS_FUNCTIONS, "raise_complaint", lambda **_: "CMP-0001")

    result = bot.chat(
        "Please raise a complaint, " + private_marker,
        [{"role": "user", "content": "previous-private-message"}],
        session_id="session-for-test",
    )

    assert result["answer"] == "Your complaint has been recorded."
    root = langfuse.observations[0]
    assert root.params["name"] == "support-chat"
    assert root.params["input"] == {
        "question_length": len("Please raise a complaint, " + private_marker),
        "history_message_count": 1,
    }
    assert [observation.params["as_type"] for observation in langfuse.observations] == [
        "span",
        "retriever",
        "chain",
        "tool",
        "chain",
    ]
    assert all(
        observation.parent is root
        for observation in langfuse.observations[1:]
    )
    assert propagated_session_ids == ["session-for-test"]
    request_contexts = [
        observation
        for observation in langfuse.observations
        if observation.params["as_type"] == "chain"
    ]
    assert request_contexts[0].params["input"]["model"] == bot.model
    assert request_contexts[0].updates[0]["output"]["stop_reason"] == "tool_use"
    recorded_data = repr(
        [
            (observation.params, observation.updates)
            for observation in langfuse.observations
        ]
    )
    assert private_marker not in recorded_data
    assert "previous-private-message" not in recorded_data


def test_chat_does_not_initialize_langfuse_without_credentials(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)

    def unexpected_client_initialization():
        raise AssertionError("Langfuse should stay disabled without both keys")

    monkeypatch.setattr(bot, "get_client", unexpected_client_initialization)
    monkeypatch.setattr(
        bot.client.messages,
        "create",
        lambda **_: model_response(
            [
                SimpleNamespace(
                    type="text",
                    text=json.dumps(
                        {
                            "conflicting_figures": [],
                            "direct_answer": "not_applicable",
                            "answer": "I can help with that.",
                            "source_files": [],
                            "confident": False,
                        }
                    ),
                )
            ],
            "end_turn",
        ),
    )

    result = bot.chat("A test question", history=[])
    assert result["answer"] == "I can help with that."
