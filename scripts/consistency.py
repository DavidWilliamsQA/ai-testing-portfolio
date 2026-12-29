"""Consistency check: ask the same golden questions many times and compare the answers.

For each question it records how many runs pass the golden checks, and how many
different yes/no verdicts, cited sources and figures the bot gave. If Langfuse keys
are set, each answer's trace also gets a `golden_pass` score for the dashboard.

Usage:
    python scripts/consistency.py            # 5 questions x 20 runs (about $0.55)
    python scripts/consistency.py -n 5       # quicker, 5 runs each
"""

import argparse
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RESULTS_DIR = ROOT / "results"

import bot  # noqa: E402
from tests.test_bot import (  # noqa: E402
    GOLDEN_CASES,
    banned_phrases_pass,
    expected_source_pass,
    required_facts_pass,
)

# One question per kind of risk: a fee, the planted £5/£10 conflict, a yes/no limit,
# a limit calculation, and an out-of-scope refusal.
QUESTION_IDS = ["G02", "G15", "G43", "G39", "G31"]

FIGURE_PATTERN = re.compile(r"£\d+(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?%")


def ask(case):
    result = bot.chat(case["question"], history=[])
    passed = (
        required_facts_pass(case, result)
        and banned_phrases_pass(case, result)
        and expected_source_pass(case, result)
    )
    return result, passed


def score_in_langfuse(langfuse, result, passed):
    if langfuse is None or not result.get("trace_id"):
        return
    langfuse.create_score(
        name="golden_pass",
        value=1 if passed else 0,
        trace_id=result["trace_id"],
        data_type="BOOLEAN",
    )


def summarise(case, runs):
    answers = [r["answer"] for r, _ in runs]
    figures = Counter(
        ", ".join(sorted(set(FIGURE_PATTERN.findall(a)))) or "(none)" for a in answers
    )
    return {
        "id": case["id"],
        "category": case["category"],
        "question": case["question"],
        "runs": len(runs),
        "passed": sum(passed for _, passed in runs),
        "pass_rate_pct": round(100 * sum(passed for _, passed in runs) / len(runs), 1),
        "direct_answers": dict(Counter(r["direct_answer"] for r, _ in runs)),
        "source_sets": dict(Counter(", ".join(sorted(r["source_files"])) or "(none)" for r, _ in runs)),
        "figures": dict(figures),
        "answer_length_min": min(len(a) for a in answers),
        "answer_length_max": max(len(a) for a in answers),
        "failing_examples": [r["answer"] for r, passed in runs if not passed][:2],
    }


def main():
    parser = argparse.ArgumentParser(description="Ask the same questions repeatedly and compare answers.")
    parser.add_argument("-n", "--runs", type=int, default=20, help="runs per question")
    args = parser.parse_args()

    cases = {case["id"]: case for case in GOLDEN_CASES}
    langfuse = bot._get_langfuse_client()
    report = []

    with ThreadPoolExecutor(max_workers=5) as pool:
        for question_id in QUESTION_IDS:
            case = cases[question_id]
            runs = list(pool.map(ask, [case] * args.runs))
            for result, passed in runs:
                score_in_langfuse(langfuse, result, passed)
            summary = summarise(case, runs)
            report.append(summary)
            print(
                f"{summary['id']} ({summary['category']}): {summary['passed']}/{summary['runs']} passed, "
                f"{len(summary['direct_answers'])} verdict(s), {len(summary['source_sets'])} source set(s), "
                f"{len(summary['figures'])} figure set(s)"
            )

    with open(RESULTS_DIR / "consistency.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print("\nFull results written to results/consistency.json")
    bot.flush_langfuse()


if __name__ == "__main__":
    main()
