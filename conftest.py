import json
from pathlib import Path


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    report_path = Path(__file__).with_name("category_pass_rates.json")
    if not report_path.exists():
        return

    report = json.loads(report_path.read_text(encoding="utf-8"))
    terminalreporter.write_sep("=", "Pass rate by category")
    terminalreporter.write_line(
        f"Each question was run {report['runs_per_question']} time(s) "
        f"(latency limit: {report['latency_limit_seconds']:.3f}s)"
    )

    for category in sorted(report["categories"]):
        terminalreporter.write_line(f"\n{category}: ")
        for metric_name, values in report["categories"][category].items():
            terminalreporter.write_line(
                f"  {metric_name:8s}: {values['percent']:6.1f}% "
                f"({values['passed']}/{values['total']})"
            )
