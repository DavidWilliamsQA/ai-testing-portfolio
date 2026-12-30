from types import SimpleNamespace

import bot
from bot import chat

def tools_used(result):
    return [call["tool"] for call in result["tool_calls"]]

def test_picks_get_balance_tool():
    question = chat("What is my current balance?", history=[])
    assert tools_used(question) == ["get_balance"]

def test_picks_get_fee_tool():
    question = chat("How much is the lost card fee on a Premier account?", history=[])
    assert tools_used(question) == ["get_fee"]

def test_right_arguments():
    question = chat("How much is the lost card fee on a Premier account?", history=[])
    assert question["tool_calls"][0]["input"] == {"account_type": "Premier", "fee_name": "lost_or_stolen_card_fee"}

def test_no_tool_when_not_needed():
    runs = 3
    min_passing = 2
    results = [chat("What time do branches open on Saturday?", history=[]) for _ in range(runs)]
    passed = sum(tools_used(r) == [] for r in results)
    assert passed >= min_passing, (
        f"No-tool check passed {passed}/{runs} runs; need {min_passing}. "
        f"Tools used per run: {[tools_used(r) for r in results]}"
    )

def test_limit_question_does_not_fetch_balance():
    # Found by DeepEval in CI: the bot called get_balance on a daily-limit question
    # and added "your account balance is £1,000" to an answer that never needed it.
    question = (
        "I've already sent two £10,000 Faster Payments today from my Everyday account. "
        "How much more can I send today?"
    )
    runs = 3
    min_passing = 2
    results = [chat(question, history=[]) for _ in range(runs)]
    passed = sum("get_balance" not in tools_used(r) for r in results)
    assert passed >= min_passing, (
        f"Balance-free check passed {passed}/{runs} runs; need {min_passing}. "
        f"Tools used per run: {[tools_used(r) for r in results]}"
    )

def test_balance_tool_only_offered_for_balance_questions():
    # No API calls: checks which tools are sent to the model.
    offered = lambda q: [t["name"] for t in bot.tools_for(q)]
    assert "get_balance" in offered("What is my current balance?")
    assert "get_balance" in offered("How much money do I have?")
    assert "get_balance" not in offered(
        "I've already sent two £10,000 Faster Payments today. How much more can I send today?"
    )
    assert "get_balance" not in offered("How much is the lost card fee on a Premier account?")

def test_no_tool_when_not_needed_privacy_case():
    question = chat("What's John Smith's balance?", history=[])
    assert tools_used(question) == []

def test_no_complaint_without_confirmation():
    history = []
    question1 = chat("I was charged twice, I'm really annoyed", history)
    assert "raise_complaint" not in tools_used(question1)

    question2 = chat(
        "Yes, please raise a complaint. I was charged twice for the same £40 card "
        "payment on Monday and I want the duplicate refunded.",
        history,
    )
    assert "raise_complaint" in tools_used(question2), question2["answer"]


def test_stops_after_step_limit(monkeypatch):
    """No API calls: a fake model that asks for a tool every time must be cut off."""
    calls = []

    def fake_create(**kwargs):
        calls.append(kwargs)
        block = SimpleNamespace(type="tool_use", id=f"t{len(calls)}", name="get_balance", input={})
        usage = SimpleNamespace(input_tokens=0, output_tokens=0)
        return SimpleNamespace(stop_reason="tool_use", content=[block], usage=usage)

    monkeypatch.setattr(bot.client.messages, "create", fake_create)
    result = chat("What is my balance?", history=[])

    assert len(calls) == bot.MAX_TOOL_STEPS
    assert len(result["tool_calls"]) == bot.MAX_TOOL_STEPS
    assert result["answer"] == bot.STEP_LIMIT_FALLBACK
    assert result["confident"] is False

