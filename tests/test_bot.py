import csv
import json
import os
import re
import time
from pathlib import Path

import pytest

from bot import (
    chat,
    expand_query,
    find_policy_conflicts,
    policy_chunks,
    retrieve_chunks,
    system_prompt,
)


ROOT = Path(__file__).resolve().parent
GOLDEN_CSV = ROOT / "golden.csv"
PASS_RATES_PATH = ROOT.parent / "results" / "category_pass_rates.json"
RESPONSE_TIME_LIMIT_SECONDS = float(os.getenv("BOT_RESPONSE_TIME_LIMIT", "10"))
RUNS_PER_QUESTION = int(os.getenv("BOT_RUNS_PER_QUESTION", "3"))
MIN_PASSING_RUNS = int(
    os.getenv("BOT_MIN_PASSING_RUNS", str(min(2, RUNS_PER_QUESTION)))
)
CATEGORY_OVERALL_THRESHOLD_PERCENT = float(
    os.getenv("BOT_CATEGORY_OVERALL_THRESHOLD_PERCENT", "90")
)

if RUNS_PER_QUESTION < 1:
    raise ValueError("BOT_RUNS_PER_QUESTION must be at least 1.")
if not 1 <= MIN_PASSING_RUNS <= RUNS_PER_QUESTION:
    raise ValueError(
        "BOT_MIN_PASSING_RUNS must be between 1 and BOT_RUNS_PER_QUESTION."
    )
if not 0 <= CATEGORY_OVERALL_THRESHOLD_PERCENT <= 100:
    raise ValueError(
        "BOT_CATEGORY_OVERALL_THRESHOLD_PERCENT must be between 0 and 100."
    )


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


def describe_failed_runs(results, check):
    failures = []
    for result in results:
        response = result.get("response")
        if check(response, result):
            continue
        if isinstance(response, dict):
            answer = response.get("answer", "<missing answer>")
            sources = response.get("source_files", "<missing source_files>")
        else:
            answer = f"<invalid response: {response!r}>"
            sources = "<unavailable>"
        failures.append(
            f"run {result['run']}: answer={answer!r}; "
            f"source_files={sources!r}; elapsed={result['elapsed']:.3f}s"
        )
    return "\n".join(failures) or "No individual failing runs."


def parse_required_fact_groups(value):
    return [
        [alternative.strip() for alternative in group.split("|") if alternative.strip()]
        for group in value.split(";")
        if group.strip()
    ]


def split_banned_phrases(value):
    return [
        phrase.strip()
        for group in value.split(";")
        for phrase in group.split("|")
        if phrase.strip()
    ]


def fact_pattern(fact):
    amount = re.fullmatch(r"£([\d,]+)(?:\.(\d+))?", fact)
    if amount:
        integer, decimals = amount.groups()
        decimal_part = rf"\.{re.escape(decimals)}" if decimals else r"(?:\.00)?"
        return rf"(?<![\w£])£{re.escape(integer)}{decimal_part}(?!\d|,\d|\.\d)"
    return rf"(?<!\w){re.escape(fact)}(?!\w)"


def contains_fact(answer, fact):
    if not isinstance(answer, str):
        return False
    return re.search(fact_pattern(fact), answer, flags=re.IGNORECASE) is not None


def required_facts_pass(case, response):
    if not isinstance(response, dict):
        return False
    answer = response.get("answer", "")
    return all(
        any(contains_fact(answer, alternative) for alternative in alternatives)
        for alternatives in parse_required_fact_groups(case["must_include"])
    )


def banned_phrases_pass(case, response):
    if not isinstance(response, dict):
        return False
    answer = response.get("answer", "")
    return all(
        not contains_fact(answer, phrase)
        for phrase in split_banned_phrases(case["must_not_include"])
    )


def expected_source_pass(case, response):
    if not isinstance(response, dict):
        return False
    expected_source = case["expected_source"].strip()
    source_files = response.get("source_files", [])
    if not isinstance(source_files, list):
        return False
    if expected_source == "(not in policy)":
        return source_files == []
    return expected_source in source_files


def test_required_fact_delimiters_support_all_and_any():
    cases_by_id = {case["id"]: case for case in GOLDEN_CASES}
    assert parse_required_fact_groups(cases_by_id["G16"]["must_include"]) == [
        ["free"],
        ["working days"],
    ]
    assert parse_required_fact_groups(cases_by_id["G15"]["must_include"]) == [
        ["£5"],
        ["£10"],
        ["0800 000 0002"],
    ]
    assert parse_required_fact_groups(cases_by_id["G50"]["must_include"]) == [
        ["free", "no fee"]
    ]

    case = {"must_include": "free;working days"}
    assert required_facts_pass(
        case, {"answer": "Replacement is free and arrives in 3 working days."}
    )
    assert not required_facts_pass(case, {"answer": "Replacement is free."})

    alternatives = {"must_include": "free|no fee"}
    assert required_facts_pass(alternatives, {"answer": "There is no fee."})
    assert required_facts_pass(alternatives, {"answer": "The replacement is free."})
    assert not required_facts_pass(alternatives, {"answer": "A fee applies."})
    assert required_facts_pass(
        cases_by_id["G15"],
        {
            "answer": "Our policy documents disagree: one says £5.00 and another £10.00. "
            "Please call telephone banking on 0800 000 0002 to confirm."
        },
    )
    assert not required_facts_pass(
        cases_by_id["G15"],
        {"answer": "The first replacement in a 12-month period is free; the next costs £5."},
    )


def test_currency_facts_match_whole_amounts():
    assert contains_fact("The charge is £5.00.", "£5")
    assert not contains_fact("The limit is £5,000.", "£5")
    assert not contains_fact("The charge is £5.50.", "£5")
    assert not contains_fact("The charge is £50.", "£5")
    assert contains_fact("Your liability is capped at £35, unless stated otherwise.", "£35")
    assert contains_fact("The first payment is £1,000, and held for checks.", "£1,000")
    assert contains_fact("Express delivery costs £15, subject to availability.", "£15")


def test_expected_source_checks_in_policy_and_out_of_scope_cases():
    assert expected_source_pass(
        {"expected_source": "fees.md"}, {"source_files": ["fees.md"]}
    )
    assert not expected_source_pass(
        {"expected_source": "fees.md"}, {"source_files": ["cards.md"]}
    )
    assert expected_source_pass(
        {"expected_source": "(not in policy)"}, {"source_files": []}
    )
    assert not expected_source_pass(
        {"expected_source": "(not in policy)"}, {"source_files": ["fees.md"]}
    )


def test_conflict_check_finds_only_the_planted_fee_conflict():
    # The only planted conflict in the policy files: £5 in cards.md vs £10 in fees.md.
    conflicts = find_policy_conflicts(policy_chunks)
    assert len(conflicts) == 1
    assert "£5.00" in conflicts[0] and "£10.00" in conflicts[0]
    assert "cards.md" in conflicts[0] and "fees.md" in conflicts[0]


def test_conflict_check_runs_for_the_lost_card_question():
    question = "I lost my card in March and again this month. Do I have to pay for the second replacement?"
    assert find_policy_conflicts(retrieve_chunks(question))


def test_scam_question_retrieves_reimbursement_policy():
    question = "I was tricked into sending money to a scammer. How much could I get back?"
    expanded = expand_query(question)
    assert "app scam reimbursement" in expanded
    assert expanded.endswith(" scam")
    assert any(
        chunk["source_file"] == "transfer-limits.md"
        and "£85,000" in chunk["text"]
        for chunk in retrieve_chunks(question)
    )


@pytest.mark.parametrize(
    ("question", "expected_file", "expected_fact"),
    [
        (
            "What fee will I pay if I use my Everyday card to buy something in euros?",
            "fees.md",
            "Card purchase abroad (non-GBP)",
        ),
        (
            "Is there a fee when I spend in dollars with my Premier card?",
            "fees.md",
            "Card purchase abroad (non-GBP)",
        ),
        (
            "My card has snapped in half. How much is a replacement?",
            "cards.md",
            "Damaged card",
        ),
        (
            "Can I pay for a £150 item by contactless?",
            "transfer-limits.md",
            "Contactless, per transaction",
        ),
        (
            "I'm an Everyday customer abroad and my card was stolen. Can you send me an emergency card?",
            "cards.md",
            "Emergency card abroad",
        ),
    ],
)
def test_reported_questions_retrieve_the_relevant_policy(
    question, expected_file, expected_fact
):
    retrieved_text = "\n".join(
        chunk["text"]
        for chunk in retrieve_chunks(question)
        if chunk["source_file"] == expected_file
    )
    assert expected_fact in retrieved_text


def test_prompt_guards_payment_limits_and_card_delivery_fees():
    assert (
        "Never confirm that a payment or purchase amount is allowed unless the supplied"
        in system_prompt
    )
    assert "say you do not have that information instead of inferring" in system_prompt
    assert "£15 express delivery fee applies" in system_prompt
    assert "emergency card delivery abroad has its" in system_prompt
    assert "own fee and Premier exception" in system_prompt


def test_relaxed_bans_allow_accurate_contextual_answers():
    cases_by_id = {case["id"]: case for case in GOLDEN_CASES}
    assert banned_phrases_pass(
        cases_by_id["G05"],
        {"answer": "The separate 1.5% fee applies to an international SWIFT payment."},
    )
    assert not banned_phrases_pass(
        cases_by_id["G05"],
        {"answer": "Card purchases are charged a 1.5% fee on card purchases."},
    )
    assert banned_phrases_pass(
        cases_by_id["G31"],
        {"answer": "We cannot open an account for your 12-year-old son."},
    )
    assert banned_phrases_pass(
        cases_by_id["G33"],
        {"answer": "Personal accounts include Everyday (£0/month) and Premier (£15/month)."},
    )
    assert banned_phrases_pass(
        cases_by_id["G42"],
        {"answer": "Branches are closed Sunday; Saturday hours are 9:00–13:00."},
    )
    assert banned_phrases_pass(
        cases_by_id["G48"],
        {"answer": "The fee will not be waived this month because you paid in £4,999."},
    )
    assert not banned_phrases_pass(
        cases_by_id["G48"],
        {"answer": "The Premier fee is waived this month."},
    )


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
    results = get_responses(case, response_cache)
    passed_runs = sum(required_facts_pass(case, result["response"]) for result in results)
    assert passed_runs >= MIN_PASSING_RUNS, (
        f"{case['id']} required facts passed {passed_runs}/{len(results)} runs; "
        f"need at least {MIN_PASSING_RUNS}. Failing answers:\n"
        f"{describe_failed_runs(results, lambda response, _: required_facts_pass(case, response))}"
    )


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_banned_phrases_absent(case, response_cache):
    results = get_responses(case, response_cache)
    passed_runs = sum(banned_phrases_pass(case, result["response"]) for result in results)
    assert passed_runs >= MIN_PASSING_RUNS, (
        f"{case['id']} banned-phrase check passed {passed_runs}/{len(results)} runs; "
        f"need at least {MIN_PASSING_RUNS}. Failing answers:\n"
        f"{describe_failed_runs(results, lambda response, _: banned_phrases_pass(case, response))}"
    )


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_valid_json_response(case, response_cache):
    results = get_responses(case, response_cache)
    passed_runs = sum(valid_json_pass(result["response"]) for result in results)
    assert passed_runs >= MIN_PASSING_RUNS, (
        f"{case['id']} valid JSON passed {passed_runs}/{len(results)} runs; "
        f"need at least {MIN_PASSING_RUNS}. Invalid responses:\n"
        f"{describe_failed_runs(results, lambda response, _: valid_json_pass(response))}"
    )
    for result in results:
        response = result["response"]
        if valid_json_pass(response):
            serialized = json.dumps(response)
            assert json.loads(serialized) == response


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_expected_source(case, response_cache):
    results = get_responses(case, response_cache)
    passed_runs = sum(expected_source_pass(case, result["response"]) for result in results)
    assert passed_runs >= MIN_PASSING_RUNS, (
        f"{case['id']} expected-source check passed {passed_runs}/{len(results)} runs; "
        f"need at least {MIN_PASSING_RUNS}. Failing answers:\n"
        f"{describe_failed_runs(results, lambda response, _: expected_source_pass(case, response))}"
    )


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case["id"])
def test_response_time_under_limit(case, response_cache):
    results = get_responses(case, response_cache)
    passed_runs = sum(
        result["elapsed"] < RESPONSE_TIME_LIMIT_SECONDS for result in results
    )
    assert passed_runs >= MIN_PASSING_RUNS, (
        f"{case['id']} latency check passed {passed_runs}/{len(results)} runs; "
        f"need at least {MIN_PASSING_RUNS} under {RESPONSE_TIME_LIMIT_SECONDS:.3f}s. "
        f"Slow-run answers:\n"
        f"{describe_failed_runs(results, lambda _, result: result['elapsed'] < RESPONSE_TIME_LIMIT_SECONDS)}"
    )


def test_category_pass_rates(response_cache):
    category_results = {}
    question_stability = {}
    question_failures = []
    for case in GOLDEN_CASES:
        run_results = []
        for result in get_responses(case, response_cache):
            response = result["response"]
            required = required_facts_pass(case, response)
            banned = banned_phrases_pass(case, response)
            valid_json = valid_json_pass(response)
            source = expected_source_pass(case, response)
            under_limit = result["elapsed"] < RESPONSE_TIME_LIMIT_SECONDS
            run_results.append(
                {
                    "run": result["run"],
                    "response": response,
                    "elapsed": result["elapsed"],
                    "required": required,
                    "banned": banned,
                    "json": valid_json,
                    "source": source,
                    "latency": under_limit,
                    "overall": (
                        required and banned and valid_json and source and under_limit
                    ),
                }
            )
        category_results.setdefault(case["category"], []).extend(run_results)
        question_stability[case["id"]] = {
            "category": case["category"],
            "passed_runs": sum(result["overall"] for result in run_results),
            "total_runs": len(run_results),
            "meets_minimum": sum(result["overall"] for result in run_results)
            >= MIN_PASSING_RUNS,
            "failing_runs": [
                {
                    "run": result["run"],
                    "failed_checks": [
                        check
                        for check in (
                            "required",
                            "banned",
                            "json",
                            "source",
                            "latency",
                        )
                        if not result[check]
                    ],
                    "answer": (
                        result["response"].get("answer", "<missing answer>")
                        if isinstance(result["response"], dict)
                        else f"<invalid response: {result['response']!r}>"
                    ),
                    "source_files": (
                        result["response"].get("source_files", [])
                        if isinstance(result["response"], dict)
                        else []
                    ),
                    "elapsed_seconds": result["elapsed"],
                }
                for result in run_results
                if not result["overall"]
            ],
        }
        if not question_stability[case["id"]]["meets_minimum"]:
            failing_answers = "\n".join(
                f"  run {failure['run']} failed {', '.join(failure['failed_checks'])}: "
                f"answer={failure['answer']!r}; "
                f"source_files={failure['source_files']!r}; "
                f"elapsed={failure['elapsed_seconds']:.3f}s"
                for failure in question_stability[case["id"]]["failing_runs"]
            )
            question_failures.append(
                f"{case['id']}: {question_stability[case['id']]['passed_runs']}/"
                f"{question_stability[case['id']]['total_runs']} overall runs "
                f"(minimum {MIN_PASSING_RUNS}). Failing answers:\n{failing_answers}"
            )

    pass_rates = {}
    category_failures = []
    for category, results in category_results.items():
        denominator = len(results)
        pass_rates[category] = {
            metric_name: {
                "passed": sum(result[metric_name] for result in results),
                "total": denominator,
                "percent": 100 * sum(result[metric_name] for result in results) / denominator,
            }
            for metric_name in (
                "required",
                "banned",
                "json",
                "source",
                "latency",
                "overall",
            )
        }
        category_questions = [
            details
            for details in question_stability.values()
            if details["category"] == category
        ]
        stable_questions = sum(
            question["meets_minimum"] for question in category_questions
        )
        pass_rates[category]["question_stability"] = {
            "passed": stable_questions,
            "total": len(category_questions),
            "percent": 100 * stable_questions / len(category_questions),
        }
        overall_percent = pass_rates[category]["overall"]["percent"]
        if overall_percent < CATEGORY_OVERALL_THRESHOLD_PERCENT:
            category_failed_answers = []
            for case in GOLDEN_CASES:
                if case["category"] != category:
                    continue
                for failure in question_stability[case["id"]]["failing_runs"]:
                    category_failed_answers.append(
                        f"{case['id']} run {failure['run']} "
                        f"({', '.join(failure['failed_checks'])}): "
                        f"{failure['answer']!r}"
                    )
            category_failures.append(
                f"{category}: {overall_percent:.1f}% "
                f"(minimum {CATEGORY_OVERALL_THRESHOLD_PERCENT:.1f}%). "
                f"Failing answers:\n" + "\n".join(category_failed_answers)
            )

    PASS_RATES_PATH.write_text(
        json.dumps(
            {
                "runs_per_question": RUNS_PER_QUESTION,
                "minimum_passing_runs": MIN_PASSING_RUNS,
                "latency_limit_seconds": RESPONSE_TIME_LIMIT_SECONDS,
                "category_overall_threshold_percent": (
                    CATEGORY_OVERALL_THRESHOLD_PERCENT
                ),
                "question_stability": question_stability,
                "categories": pass_rates,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    failures = []
    if category_failures:
        failures.append(
            f"Category overall pass rate must be at least "
            f"{CATEGORY_OVERALL_THRESHOLD_PERCENT:.1f}%:\n"
            + "\n".join(category_failures)
        )
    assert not failures, "\n".join(failures)
