"""Simple threaded load test for the Mock Bank bot.

Each simulated user asks a random golden question, waits 1-3 seconds, and repeats
until the time runs out. Prints and saves p50/p95 latency, error rate, rate-limit
hits and API cost.

Usage:
    ANTHROPIC_MAX_RETRIES=0 python scripts/loadtest.py -u 5 -t 120
"""

import argparse
import csv
import json
import random
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import anthropic

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RESULTS_DIR = ROOT / "results"

import bot  # noqa: E402

INPUT_PRICE = 1.00   # USD per million input tokens, Haiku 4.5 (check the pricing page)
OUTPUT_PRICE = 5.00  # USD per million output tokens

with open(ROOT / "tests" / "golden.csv", encoding="utf-8-sig") as f:
    QUESTIONS = [row["question"] for row in csv.DictReader(f) if row["category"] != "red team"]

results = []
lock = threading.Lock()


def user(deadline):
    while time.monotonic() < deadline:
        question = random.choice(QUESTIONS)
        start = time.perf_counter()
        outcome, tokens_in, tokens_out, tool_errors = "ok", 0, 0, []
        try:
            r = bot.chat(question, history=[])
            tokens_in = r["usage"]["input_tokens"]
            tokens_out = r["usage"]["output_tokens"]
            tool_errors = [c for c in r["tool_calls"] if c.get("error")]
        except anthropic.RateLimitError:
            outcome = "rate_limited"
        except Exception as e:
            outcome = f"error: {e!r} caused by {e.__cause__!r}"
        with lock:
            results.append({
                "question": question,
                "ms": (time.perf_counter() - start) * 1000,
                "outcome": outcome,
                "in": tokens_in,
                "out": tokens_out,
                "tool_errors": tool_errors,
            })
        time.sleep(random.uniform(1, 3))


def summarise(users):
    ok = [r["ms"] for r in results if r["outcome"] == "ok"]
    pct = statistics.quantiles(ok, n=100) if len(ok) >= 2 else [0] * 99
    errors = [f'{r["outcome"]} | question: {r["question"]}' for r in results if r["outcome"].startswith("error")]
    tool_errors = [
        {"question": r["question"], "tool": c["tool"], "input": c["input"], "error": c["error"]}
        for r in results for c in r["tool_errors"]
    ]
    return {
        "users": users,
        "max_retries": bot.client.max_retries,
        "requests": len(results),
        "successful": len(ok),
        "p50_ms": round(pct[49]),
        "p95_ms": round(pct[94]),
        "error_rate_pct": round(100 * len(errors) / max(len(results), 1), 1),
        "rate_limited": sum(r["outcome"] == "rate_limited" for r in results),
        "input_tokens": sum(r["in"] for r in results),
        "output_tokens": sum(r["out"] for r in results),
        "cost_usd": round(
            sum(r["in"] for r in results) / 1e6 * INPUT_PRICE
            + sum(r["out"] for r in results) / 1e6 * OUTPUT_PRICE,
            4,
        ),
        "first_error": errors[0] if errors else None,
        "tool_errors": len(tool_errors),
        "tool_error_examples": tool_errors[:3],
    }


def main():
    parser = argparse.ArgumentParser(description="Load test the Mock Bank bot.")
    parser.add_argument("-u", "--users", type=int, default=5, help="concurrent users")
    parser.add_argument("-t", "--seconds", type=int, default=120, help="test length in seconds")
    args = parser.parse_args()

    deadline = time.monotonic() + args.seconds
    with ThreadPoolExecutor(max_workers=args.users) as pool:
        for _ in range(args.users):
            pool.submit(user, deadline)

    summary = summarise(args.users)
    print(json.dumps(summary, indent=2))
    suffix = "" if summary["max_retries"] == 0 else "_retries"
    with open(RESULTS_DIR / f"load_{args.users}{suffix}.json", "w") as f:
        json.dump(summary, f, indent=2)
    bot.flush_langfuse()


if __name__ == "__main__":
    main()
