# Running the bot and the test suites

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file with your API key:

```
ANTHROPIC_API_KEY=your-key-here
```

Langfuse tracing is optional. To enable it, add your Langfuse project keys to the
same `.env` file. Leave these unset to run without tracing:

```
LANGFUSE_PUBLIC_KEY=your-public-key
LANGFUSE_SECRET_KEY=your-secret-key
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

For a non-EU Langfuse project, set `LANGFUSE_BASE_URL` to its region-specific
host. Traces include model names, token usage, retrieved policy excerpts,
source filenames, and structural summaries, but do not include raw customer
messages, conversation content, tool arguments, account-specific tool results,
or final answers. A `get_fee` observation includes the returned policy fee.
Short-lived CLI runs flush pending traces before exit.

Then start the terminal chat bot:

```bash
python bot.py
```

Type `exit` or `quit` to end the conversation. The bot removes common words, adds simple synonyms to the question, then retrieves the five most relevant policy sections for each question and keeps earlier turns as conversation context.

To run the questions in `tests/bot_test_questions.json` as a batch instead, run:

```bash
python bot.py --batch
```

Batch mode writes each question's expected-answer metadata alongside the bot's answer, source files, and confidence to `results/bot_test_run.json`; it does not overwrite `week1/test_run.json`. To use different paths:

```bash
python bot.py --batch --questions path/to/questions.json --output path/to/results.json
```

Run the 54-question golden suite with:

```bash
pytest tests/test_bot.py
```

Set `BOT_RESPONSE_TIME_LIMIT` to change the per-answer latency limit (default: 10 seconds), and `BOT_RUNS_PER_QUESTION` to change repeated runs (default: 3). By default at least 2 runs per question must pass each check (`BOT_MIN_PASSING_RUNS`), and the combined overall pass rate must be at least 90% in every category (`BOT_CATEGORY_OVERALL_THRESHOLD_PERCENT`):

```bash
BOT_RUNS_PER_QUESTION=3 BOT_MIN_PASSING_RUNS=2 \
BOT_CATEGORY_OVERALL_THRESHOLD_PERCENT=90 BOT_RESPONSE_TIME_LIMIT=15 \
pytest tests/test_bot.py
```

In `tests/golden.csv`, separate required-fact groups with `;` to require all of them,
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

The test run also writes `results/category_pass_rates.json` and a readable
`results/category_pass_rates.html` report. The HTML report contains category metrics,
per-question stability, and expandable raw JSON.

Run the agent (tool use) tests with:

```bash
pytest tests/test_agent.py
```

The step-limit test uses a fake model and makes no API calls, so it can run on its own for free:

```bash
pytest tests/test_agent.py -k step_limit
```

Run the 20-question DeepEval suite (AI-graded checks, judged by Claude Sonnet) with:

```bash
deepeval test run tests/test_deepeval_bot.py
```

The full results, including each metric's score and the judge's reasoning, are
saved to `.deepeval/.latest_run_full.json`.

Run the red team with [Promptfoo](https://www.promptfoo.dev) (needs Node.js):

```bash
npx promptfoo@latest redteam generate   # creates redteam.yaml; skip to rerun the same attacks
npx promptfoo@latest redteam eval
npx promptfoo@latest view
```

`redteam/chat.py` connects Promptfoo to the bot. A full run takes about 22 minutes and makes
roughly 1,300 API calls. Generated files (`redteam/redteam.yaml`, exported results) are kept
out of git.

Run the load test with:

```bash
ANTHROPIC_MAX_RETRIES=0 python scripts/loadtest.py -u 5 -t 120
```

`-u` is the number of concurrent users and `-t` the length in seconds. With
`ANTHROPIC_MAX_RETRIES=0`, rate-limit errors are counted instead of retried. The
summary prints at the end and is saved to `results/load_<users>.json` (or
`results/load_<users>_retries.json` with retries on). A 2-minute, 50-user run costs about $8.

Run the consistency check (5 questions × 20 runs, about $0.55) with:

```bash
python scripts/consistency.py
```

Use `-n 5` for a quicker run. Results go to `results/consistency.json`. If Langfuse keys are
set, each answer's trace also gets a `golden_pass` score.

## Run the tests in GitHub Actions

The `Bot pytest suite` workflow runs when started manually. To enable the
live API-backed tests, add a repository Actions secret named
`ANTHROPIC_API_KEY` under **Settings → Secrets and variables → Actions**. The
suite makes 150 API calls by default (50 questions × 3 runs), so workflow runs
may incur API usage costs.

To start a run, open the repository's **Actions** tab, select
**Bot pytest suite**, choose **Run workflow**, select a branch, and start it.
Each run uses three runs per question.

The DeepEval suite runs in the same workflow after the golden suite. Its results are uploaded as the `deepeval-results`
artifact.

If the secret is missing, the workflow emits a warning and skips the live API
test step. When the suite runs, the JSON and HTML reports
are uploaded as the `bot-test-reports` workflow artifact and pass rates appear
in the Actions run summary.
