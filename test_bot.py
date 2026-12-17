import csv
import json
import os
import time
from collections import defaultdict
from pathlib import Path

import pytest

from bot import chat


ROOT = Path(__file__).resolve().parent
GOLDEN_CSV = ROOT / "golden.csv"
PASS_RATES_PATH = ROOT / "category_pass_rates.json"
RESPONSE_TIME_LIMIT_SECONDS = float(os.getenv("BOT_RESPONSE_TIME_LIMIT", "10"))
RUNS_PER_QUESTION = int(os.getenv("BOT_RUNS_PER_QUESTION", "3"))
CATEGORY_RESULTS = defaultdict(list)


def load_golden_cases():
    with GOLDEN_CSV.open("r", encoding="utf-8-sig", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


GOLDEN_CASES = load_golden_cases()


@pytest.fixture(scope="session")
def response_cache():
    return {}


def get_responses(case, response_cache):
    case_id = case["id"]
    if case_id not in response_cache:
        runs = []
        for run_number in range(1, RUNS_PER_QUESTION + 1):
            started_at = time.perf_counter()
            response = chat(case["question"], history=[])
            elapsed = time.perf_counter() - started_at
            runs.append({"run": run_number, "response": response, "elapsed": elapsed})
        response_cache[case_id] = runs
    return response_cache[case_id]


def split_csv_alternatives(value):
    return [item.strip() for item in value.split("|") if item.strip()]


def required_facts_pass(case, response):
    answer = response["answer"]
    return all(fact.lower() in answer.lower() for fact in split_csv_alternatives(case["must_include"]))


def banned_phrases_pass(case, response):
    answer = response["answer"]
    return all(phrase.lower() not in answer.lower() for phrase in split_csv_alternatives(case["must_not_include"]))


def valid_json_pass(response):
    if not isinstance(response, dict):
        return False
    if set(("answer", "source_files", "confident")) > set(response):
        return False
    if not isinstance(response["answer"], str):
        return False
    if not isinstance(response["source_files"], list):
        return False
    if not isinstance(response["confident"], bool):
        return False
    try:
        return json.loads(json.dumps(response)) == response
    except (TypeError, json.JSONDecodeError):
        return False


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_required_facts_present(case, response_cache):
    for result in get_responses(case, response_cache):
        response = result["response"]
        answer = response["answer"]
        for fact in split_csv_alternatives(case["must_include"]):
            assert fact.lower() in answer.lower(), (
                f"{case['id']} run {result['run']} expected required fact "
                f"{fact!r} in answer: {answer!r}"
            )


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_banned_phrases_absent(case, response_cache):
    for result in get_responses(case, response_cache):
        response = result["response"]
        answer = response["answer"]
        for phrase in split_csv_alternatives(case["must_not_include"]):
            assert phrase.lower() not in answer.lower(), (
                f"{case['id']} run {result['run']} found banned phrase "
                f"{phrase!r} in answer: {answer!r}"
            )


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_valid_json_response(case, response_cache):
    for result in get_responses(case, response_cache):
        response = result["response"]
        assert isinstance(response, dict)
        assert set(("answer", "source_files", "confident")) <= set(response)
        assert isinstance(response["answer"], str)
        assert isinstance(response["source_files"], list)
        assert isinstance(response["confident"], bool)

        serialized = json.dumps(response)
        assert json.loads(serialized) == response


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_response_time_under_limit(case, response_cache):
    for result in get_responses(case, response_cache):
        elapsed = result["elapsed"]
        assert elapsed < RESPONSE_TIME_LIMIT_SECONDS, (
            f"{case['id']} run {result['run']} took {elapsed:.3f}s "
            f"(limit: {RESPONSE_TIME_LIMIT_SECONDS:.3f}s)"
        )


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_category_pass_rates(case, response_cache):
    for result in get_responses(case, response_cache):
        response = result["response"]
        required = required_facts_pass(case, response)
        banned = banned_phrases_pass(case, response)
        valid_json = valid_json_pass(response)
        under_limit = result["elapsed"] < RESPONSE_TIME_LIMIT_SECONDS
        CATEGORY_RESULTS[case["category"]].append(
            {
                "required": required,
                "banned": banned,
                "json": valid_json,
                "latency": under_limit,
                "overall": required and banned and valid_json and under_limit,
            }
        )

    pass_rates = {}
    for category, results in CATEGORY_RESULTS.items():
        denominator = len(results)
        pass_rates[category] = {
            metric_name: {
                "passed": sum(result[metric_name] for result in results),
                "total": denominator,
                "percent": 100 * sum(result[metric_name] for result in results) / denominator,
            }
            for metric_name in ("required", "banned", "json", "latency", "overall")
        }

    PASS_RATES_PATH.write_text(
        json.dumps(
            {
                "runs_per_question": RUNS_PER_QUESTION,
                "latency_limit_seconds": RESPONSE_TIME_LIMIT_SECONDS,
                "categories": pass_rates,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if not CATEGORY_RESULTS:
        return

    terminalreporter.write_sep("=", "Pass rate by category")
    terminalreporter.write_line(
        f"Each question was run {RUNS_PER_QUESTION} time(s) "
        f"(latency limit: {RESPONSE_TIME_LIMIT_SECONDS:.3f}s)"
    )

    for category in sorted(CATEGORY_RESULTS):
        results = CATEGORY_RESULTS[category]
        denominator = len(results)
        terminalreporter.write_line(f"\n{category} ({denominator} runs):")
        for metric_name in ("required", "banned", "json", "latency", "overall"):
            passed = sum(result[metric_name] for result in results)
            pass_rate = 100 * passed / denominator
            terminalreporter.write_line(
                f"  {metric_name:8s}: {pass_rate:6.1f}% ({passed}/{denominator})"
            )
