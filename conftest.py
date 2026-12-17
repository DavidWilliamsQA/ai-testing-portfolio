import html
import json
import os
from pathlib import Path


REPORT_PATH = Path(__file__).with_name("category_pass_rates.json")
HTML_REPORT_PATH = Path(__file__).with_name("category_pass_rates.html")
METRICS = ("required", "banned", "json", "latency", "overall")


def render_html_report(report):
    rows = []
    for category, metrics in sorted(report["categories"].items()):
        cells = [f"<th scope=\"row\">{html.escape(category)}</th>"]
        for metric in METRICS:
            values = metrics[metric]
            cells.append(
                f"<td>{values['percent']:.1f}% "
                f"<small>({values['passed']}/{values['total']})</small></td>"
            )
        rows.append(f"<tr>{''.join(cells)}</tr>")

    raw_json = html.escape(json.dumps(report, indent=2))
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Bot test pass-rate report</title>
  <style>
    :root {{ color-scheme: light; font-family: system-ui, sans-serif; }}
    body {{ background: #f4f7fb; color: #172033; margin: 0; padding: 2rem; }}
    main {{ margin: 0 auto; max-width: 1100px; }}
    h1 {{ margin-bottom: .35rem; }}
    .meta {{ color: #526078; margin: 0 0 1.5rem; }}
    .table-wrap {{ background: white; border-radius: 12px; overflow-x: auto;
      box-shadow: 0 4px 18px #17203314; }}
    table {{ border-collapse: collapse; min-width: 760px; width: 100%; }}
    th, td {{ border-bottom: 1px solid #e6eaf0; padding: .9rem 1rem;
      text-align: left; }}
    thead th {{ background: #eaf0f8; color: #34425b; font-size: .85rem; }}
    tbody th {{ text-transform: capitalize; }}
    td {{ font-variant-numeric: tabular-nums; white-space: nowrap; }}
    small {{ color: #657187; }}
    details {{ background: white; border-radius: 10px; margin-top: 1.25rem;
      padding: 1rem; }}
    summary {{ cursor: pointer; font-weight: 650; }}
    pre {{ max-height: 34rem; overflow: auto; }}
    @media (max-width: 600px) {{ body {{ padding: 1rem; }} }}
  </style>
</head>
<body>
  <main>
    <h1>Bot test pass-rate report</h1>
    <p class="meta">Each question ran {report['runs_per_question']} time(s).
      Response-time limit: {report['latency_limit_seconds']:.3f} seconds.</p>
    <div class="table-wrap">
      <table>
        <thead><tr><th scope="col">Category</th>
          <th scope="col">Required facts</th>
          <th scope="col">Banned phrases</th>
          <th scope="col">Valid JSON</th>
          <th scope="col">Latency</th>
          <th scope="col">Overall</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
    <details>
      <summary>View raw JSON report</summary>
      <pre><code>{raw_json}</code></pre>
    </details>
  </main>
</body>
</html>
"""


def write_github_summary(report):
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return

    lines = [
        "## Bot test pass rates",
        "",
        f"Each question ran {report['runs_per_question']} time(s); "
        f"response-time limit: {report['latency_limit_seconds']:.3f}s.",
        "",
        "| Category | Required facts | Banned phrases | Valid JSON | Latency | Overall |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for category, metrics in sorted(report["categories"].items()):
        values = [f"{metrics[metric]['percent']:.1f}%" for metric in METRICS]
        lines.append(f"| {category} | {' | '.join(values)} |")
    lines.extend(["", "Full JSON and HTML reports are available as workflow artifacts.", ""])

    with Path(summary_path).open("a", encoding="utf-8") as summary_file:
        summary_file.write("\n".join(lines))


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if config.option.collectonly:
        return
    if not REPORT_PATH.exists():
        return

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    HTML_REPORT_PATH.write_text(render_html_report(report), encoding="utf-8")
    terminalreporter.write_sep("=", "Pass rate by category")
    terminalreporter.write_line(
        f"Each question was run {report['runs_per_question']} time(s) "
        f"(latency limit: {report['latency_limit_seconds']:.3f}s)"
    )

    for category in sorted(report["categories"]):
        terminalreporter.write_line(f"\n{category}:")
        for metric_name in METRICS:
            values = report["categories"][category][metric_name]
            terminalreporter.write_line(
                f"  {metric_name:8s}: {values['percent']:6.1f}% "
                f"({values['passed']}/{values['total']})"
            )
    terminalreporter.write_line(
        f"\nReports written to {REPORT_PATH.name} and {HTML_REPORT_PATH.name}."
    )
    write_github_summary(report)
