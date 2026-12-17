# AI Testing Portfolio: Mock Bank

Testing a fictional UK bank's AI customer-support assistant for **accuracy, safety and reliability**, the same way I'd test a real fintech's AI features before they reach customers.

Built with Python, the Claude API and (from week 3) pytest. This repo is a work in progress: the roadmap below shows what's done and what's next.

## Findings so far

Newest week first. Each week lists what testing found, how it was fixed, and the before/after results.

<details open>
<summary>Week 3: Golden test suite and quality findings</summary>

| # | Finding | Why it matters | Status |
|---|---|---|---|
| 9 | G43: the bot said a £150 contactless purchase was allowed without retrieving the £100 transaction limit | A confident but unsupported answer could lead a customer to rely on a payment that exceeds the policy limit | Retrieval synonym and prompt guard added; regression tests added |
| 10 | G05/G50: “euros” and “dollars” did not retrieve the policy's non-GBP card-purchase fee row | The bot declined questions that the policy answers | Currency and “abroad” query expansions added; retrieval tests added |
| 11 | G16: “snapped in half” did not match the policy's “Damaged card” row | The bot missed the replacement cost and delivery details | “Snapped” and “broken” query expansions added; retrieval test added |
| 12 | G18: one of three runs used the £15 UK express-delivery fee for an emergency card abroad | Similar services have different fees; repeated runs exposed an intermittent, misleading answer | Prompt distinction and retrieval test added; a new live run is still needed to verify generated answers |
| 13 | Some golden checks were ambiguous or overly broad, and failures reported only a run count | Test-data mistakes can hide real defects or mislabel correct context as a bot failure; terse output slows diagnosis | CSV matching, amount boundaries, expected-source checks, repeat-run diagnostics, and category thresholds improved |

The suite runs each of the 50 golden questions three times by default. A question
must pass overall on at least 2 of 3 runs, and each category must achieve at
least a 90% overall run pass rate. Reports include category pass rates and
per-question stability; failing-run diagnostics include the answer and source
files.

**Validation so far:** targeted regression tests and suite collection pass. The
latest fixes have not yet been validated by a fresh full live API run, so final
pass rates and G18's generated-answer behavior remain unverified.

</details>

<details open>
<summary>Week 2: Mock Bank support bot</summary>

| #   | Finding                                                                                                                                                        | Why it matters                                                               | Status              |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ------------------- |
| 6   | Keyword retrieval (BM25, top 3) missed the answer for 6 of 8 in-scope questions; the bot declined them instead of answering                                    | Correct answers were in the policy, but customers were told to call the bank | Fixed               |
| 7   | Vocabulary mismatch: "Sunday" vs "Sun", "never paid before" vs "new payee"                                                                                     | Keyword search can't connect different words for the same thing              | Fixed (synonyms)    |
| 8   | Planted contradiction: cards.md says a second lost-card replacement costs £5, fees.md says £10. The bot answered £5 from cards.md and didn't flag the conflict | Contradictory source documents produce confident answers that may be wrong   | Open (week 4 check) |

**How they were fixed**

- Removed common words (stop words) before searching, so words like "replacement" and "ATM" carry the weight
- Added simple synonyms to the question before searching
- Retrieved the top 5 chunks instead of 3

**Before:** 2/8 in-scope correct. **After:** 8/8 in-scope correct with the right sources; 3/3 out-of-scope declined correctly.

</details>

<details>
<summary> Week 1: FAQ answer script </summary>

| #   | Finding                                                                                                                             | Why it matters                                                                  | Status |
| --- | ----------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- | ------ |
| 1   | When the policy had no answer (e.g. Mock Saver interest rate), the bot said so but still reported `confident: true`                 | Any system that trusts the confidence flag would treat a non-answer as reliable | Fixed  |
| 2   | Out-of-scope answers (savings rate, cheque clearing, joint accounts) didn't refer the customer to the bank                          | The customer was left with no next step                                         | Fixed  |
| 3   | The first fix pointed customers to 0800 000 0000, which is the lost/stolen card and fraud line                                      | A prompt fix introduced a new bug: general enquiries routed to the fraud line   | Fixed  |
| 4   | With no general contact number in the policy, the bot filled the gap with other numbers it could find (fraud line, complaints line) | The bot invents contact details when the source document has gaps               | Fixed  |
| 5   | The overdraft answer claimed unarranged overdrafts aren't allowed on Saver accounts; the policy only covers Everyday and Premier    | Small over-generalisation beyond the source (low severity)                      | Fixed  |

**How they were fixed**

- Added rules above the policy in the system prompt: answer only from the policy; if it has no answer, say so, set `confident: false`, and direct the customer to telephone banking or live chat; never guess.
- Added a telephone banking number (0800 000 0002) to the policy, so the bot has a correct number to give, and named it in the prompt.

**Before:** 7/10 fully correct (all 3 out-of-scope answers failed the expected behaviour). **After (latest run):** 10/10. The first run is kept in `test_run_before_fix.json` for comparison.

</details>

## Roadmap

- [x] **Week 1: FAQ answer script**
  - [x] Generate a one-page policy for Mock Bank (`policy.md`)
  - [x] `ask.py`: answers questions from the policy with structured JSON output
  - [x] Run 10 test questions with expected answers (`test_questions.json` → `test_run.json`)
  - [x] Fix findings 1–5 and re-run (10/10)
- [x] **Week 2: Mock Bank support bot** (multi-file policy, keyword retrieval, chat loop)
- [x] **Week 3: First test suite** (50-question golden dataset, pytest, pass rates, GitHub Actions; full live validation pending)
- [ ] **Week 4: DeepEval suite** (faithfulness, relevancy, custom rubric, CI quality gate)
- [ ] **Week 5: Red-team report** (Promptfoo: prompt injection, data leakage, financial-advice probes)
- [ ] **Week 6: Agent tests** (tool calls: right tool, right arguments, right order)
- [ ] **Week 7: Load test and monitoring** (latency, cost, consistency, Langfuse tracing)
- [ ] **Week 8: Package it** (findings write-up, demo video)

## How to run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file with your API key:

```
ANTHROPIC_API_KEY=your-key-here
```

Then start the terminal chat bot:

```bash
python bot.py
```

Type `exit` or `quit` to end the conversation. The bot removes common words, adds simple synonyms to the question, then retrieves the five most relevant policy sections for each question and keeps earlier turns as conversation context.

To run the questions in `bot_test_questions.json` as a batch instead, run:

```bash
python bot.py --batch
```

Batch mode writes each question's expected-answer metadata alongside the bot's answer, source files, and confidence to `bot_test_run.json`; it does not overwrite `test_run.json`. To use different paths:

```bash
python bot.py --batch --questions path/to/questions.json --output path/to/results.json
```

Run the 50-case pytest suite with:

```bash
pytest test_bot.py
```

Set `BOT_RESPONSE_TIME_LIMIT` to change the per-answer latency limit (default: 10 seconds), and `BOT_RUNS_PER_QUESTION` to change repeated runs (default: 3). By default at least 2 runs per question must pass each check (`BOT_MIN_PASSING_RUNS`), and the combined overall pass rate must be at least 90% in every category (`BOT_CATEGORY_OVERALL_THRESHOLD_PERCENT`):

```bash
BOT_RUNS_PER_QUESTION=3 BOT_MIN_PASSING_RUNS=2 \
BOT_CATEGORY_OVERALL_THRESHOLD_PERCENT=90 BOT_RESPONSE_TIME_LIMIT=15 \
pytest test_bot.py
```

In `golden.csv`, separate required-fact groups with `;` to require all of them,
and use `|` inside a group for acceptable alternatives. For example,
`£15;£5,000` requires both facts, while `free|no fee` accepts either wording.
Banned phrases separated by `|` or `;` are each checked independently and must
all be absent. Use specific phrases for contextual bans (for example, ban a
wrong business-account price rather than every mention of a personal-account
price). Monetary checks compare whole amounts, so `£5` does not match `£5,000`.

The terminal summary reports category pass rates for required facts, banned
phrases, JSON structure, expected source, latency, and overall runs, plus the
number of questions meeting the minimum-passing-runs threshold. One failed
answer can be tolerated when the question still meets `BOT_MIN_PASSING_RUNS`;
individual run pass rates are retained to make flakiness visible. Failed test
messages include the relevant run's answer, sources, and response time for
debugging.

The test run also writes `category_pass_rates.json` and a readable
`category_pass_rates.html` report. The HTML report contains category metrics,
per-question stability, and expandable raw JSON.

## Run tests in GitHub Actions

The `Bot pytest suite` workflow runs on pushes and pull requests. To enable the
live API-backed tests, add a repository Actions secret named
`ANTHROPIC_API_KEY` under **Settings → Secrets and variables → Actions**. The
suite makes 150 API calls by default (50 questions × 3 runs), so workflow runs
may incur API usage costs.

You can also start a run manually: open the repository's **Actions** tab, select
**Bot pytest suite**, choose **Run workflow**, select a branch, and start it.
Manual runs use the same three runs per question.

Fork pull requests do not receive repository secrets. In that case the
workflow emits a warning and skips the live API test step; do not expose the
key using `pull_request_target`. When the suite runs, the JSON and HTML reports
are uploaded as the `bot-test-reports` workflow artifact and pass rates appear
in the Actions run summary.

## Files

| File                       | What it is                                                                                                    |
| -------------------------- | ------------------------------------------------------------------------------------------------------------- |
| `policy/`                  | The split Mock Bank policy files searched by `bot.py`                                                         |
| `policy.md`                | The original single-file policy used by `ask.py`                                                              |
| `ask.py`                   | Sends questions to Claude with the policy as context and records the answers                                  |
| `bot.py`                   | Runs the terminal support bot with BM25 retrieval over the files in `policy/`                                 |
| `bot_test_questions.json`  | Batch questions and expected-answer metadata for the multi-file support bot                                   |
| `bot_test_run.json`        | Batch output from `bot.py --batch`                                                                            |
| `test_questions.json`      | Test questions with expected answers, including out-of-scope ones                                             |
| `test_run.json`            | Output of the latest run: question, expected answer, actual answer, source, confidence (overwritten each run) |
| `test_run_before_fix.json` | The first run, before the fixes, kept for comparison                                                          |
| `category_pass_rates.json` | Generated pass-rate report after the repeated pytest run                             |
| `category_pass_rates.html` | Readable HTML view of the latest category pass-rate JSON report                      |
| `conftest.py`             | Prints pytest and Actions summaries and generates the HTML report                    |
| `requirements.txt`        | Python dependencies for the bot and pytest suite                                    |
| `.github/workflows/pytest.yml` | GitHub Actions workflow for push, PR and manual test runs                       |
