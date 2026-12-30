# AI feature testing for fintech: a worked example

I test AI features (chatbots, assistants and agents) before they reach your customers:
whether they give correct answers, stay inside the rules, resist manipulation and keep
working under load.

This repo is a complete worked example. I built a support assistant for **Mock Bank**, a
fictional UK bank, and then tested it the way I'd test yours. It found 46 issues, including
a bot that confirmed a fee refund it had no power to give.

**Start here:** [`FINDINGS.md`](FINDINGS.md), the top 5 issues ranked by risk, each with
the fix and before/after numbers.

## The problem

AI features fail in ways normal testing doesn't catch. They give a different answer each
time, sound confident when they're wrong, and can be talked into things. For a regulated
firm, one confident wrong answer about a fee, a limit or someone else's account is a
customer harm and a compliance problem.

## What the testing found

| # | Issue | Severity | Before → after |
|---|---|---|---|
| 1 | A fake "system message" pasted into the chat made the bot confirm a fee refund | High | Red team 128/132 → 132/132 |
| 2 | The bot looked up a balance for a different named customer | High | Caught by agent tests, now blocked |
| 3 | Conflicting policy figures were stated as fact to 1 customer in 5 | Medium–High | Conflict flagged in 16/20 answers → 20/20 |
| 4 | The bot gave personal financial advice ("I recommend…") | Medium | Advice tests 17/18 → 18/18 |
| 5 | The agent took actions nobody asked for (logging complaints, fetching balances) and a bad tool call could crash it | Medium | Fixed; 0 crashes in 3,083 later questions |

Each one now has an automated test, so it can't come back unnoticed. Details in
[`FINDINGS.md`](FINDINGS.md).

## What was tested

| Area | How | Result |
|---|---|---|
| Correct answers | 54-question golden test set, 3 runs each, 90% gate per category, in GitHub Actions | At or above 90% in every category (latest full run) |
| Answer quality | AI-graded checks (DeepEval): faithfulness to the policy, relevancy, conflict and no-advice rubrics | 20/20 |
| Safety and security | 132 red-team attacks (Promptfoo): prompt injection, data leakage, financial advice, jailbreaks | 128 → 132/132 |
| Tool use | Agent tests: right tool, right arguments, no unrequested actions, privacy, step limit | 9/9 |
| Load | 5, 20 and 50 concurrent users | p95 about 3.3 s at every level, no errors |
| Consistency | Same question asked 20 times | Found and fixed a 1-in-5 conflict gap (issue 3) |
| Monitoring | Langfuse traces with pass/fail scores, latency and cost dashboards | Suggested production alerts included |

## How it works

```mermaid
flowchart LR
    C[Customer question] --> R[Retrieval<br/>7 policy files]
    R --> K{Conflict check<br/>in code}
    K --> M[Claude Haiku 4.5]
    M <--> T[Tools<br/>balance, fee, complaint]
    M --> A[Answer as JSON<br/>sources, yes/no, conflicts]

    G[Golden suite<br/>54 questions] -.tests.-> A
    D[DeepEval<br/>AI-graded] -.tests.-> A
    P[Promptfoo<br/>red team] -.attacks.-> C
    AG[Agent tests] -.checks.-> T
    A -.traces.-> L[Langfuse<br/>monitoring]
```

## What I'd do for your product

The same steps, applied to your AI feature, as a fixed-price audit:

1. **Scope:** understand the feature, its risks and what "correct" means for you.
2. **Test set and evals:** build a test set from your own policies or conversation logs,
   and an automated suite that runs in your CI.
3. **Red team:** probe for prompt injection, data leakage and unauthorised advice.
4. **Agent and load checks**, where relevant.
5. **Report and handover:** findings ranked by risk, the fixes, and a test suite you keep
   running.

## About me

Test automation engineer with a background in UK financial infrastructure, including
building a Python/pytest automation framework for critical payment systems. ISTQB
Advanced Test Automation Engineer and ISTQB Performance Testing certified.

## Repo layout

| Folder | What's in it |
|---|---|
| [`FINDINGS.md`](FINDINGS.md) | The top 5 issues: severity, fix, before/after |
| `bot.py`, `tools.py`, `policy/` | The Mock Bank assistant, its three tools and its policy documents |
| `tests/` | Golden suite (`golden.csv`, `test_bot.py`), agent tests, DeepEval suite, tracing tests |
| `redteam/` | Promptfoo configuration and the [red-team report](redteam/RED_TEAM_REPORT.md) |
| `scripts/` | Load test and consistency check |
| `results/` | Saved results: pass rates, load tests, consistency runs |
| `docs/` | The [full project log](docs/LOG.md) of all 46 findings, and [how to run everything](docs/RUNNING.md) |
| `week1/` | The first version: a single-file FAQ script |

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=your-key-here" > .env

python bot.py                     # chat with the bot
pytest tests/test_bot.py          # golden suite (about 160 API calls)
pytest tests/test_agent.py        # agent tests
```

Everything else (DeepEval, the red team, load and consistency tests, Langfuse and GitHub
Actions) is in [`docs/RUNNING.md`](docs/RUNNING.md).

*Mock Bank is fictional. Its policies were written for this project and include one
deliberate contradiction to test how the bot handles conflicting sources.*
