"""A short summary of one load test, with pass/fail against the launch targets.

Usage (inside the api container): python /loadtest/summary.py <name> <users> <api procs> <slots>
Reads loadtest/results/<name>_stats.csv, <name>_failures.csv and <name>-check.json.
"""

import csv
import json
import sys
from pathlib import Path

RESULTS = Path("/loadtest/results")
SAVES = {"POST start run", "POST reject"}
DELIBERATE = "refused: daily quota reached"  # 429 for tight quotas, by design


def ms(value: str) -> str:
    return "-" if value in ("", "N/A") else f"{int(float(value)) / 1000:.2f}s"


def verdict(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def main() -> None:
    name, users, procs, slots = sys.argv[1:5]
    rows = list(csv.DictReader(open(RESULTS / f"{name}_stats.csv")))
    pages = [r for r in rows if r["Name"] and not r["Name"].startswith("setup")]
    total = next(r for r in rows if r["Name"] == "Aggregated")
    print(f"== {name}: {users} people, API processes {procs}, worker slots {slots}")
    print(f"{'what':32} {'count':>7} {'failed':>6} {'p50':>7} {'p95':>7}")
    for r in pages:
        if r["Name"] in ("Aggregated", DELIBERATE):
            continue
        print(
            f"{r['Name'][:32]:32} {r['Request Count']:>7} {r['Failure Count']:>6}"
            f" {ms(r['50%']):>7} {ms(r['95%']):>7}"
        )

    requests = int(total["Request Count"])
    failed = int(total["Failure Count"])
    reads = [r for r in pages if r["Type"] == "GET"]
    saves = [r for r in pages if r["Name"] in SAVES]
    wait = next((r for r in pages if r["Name"] == "wait to start"), None)
    worst_read = max((float(r["95%"]) for r in reads), default=0)
    worst_save = max((float(r["95%"]) for r in saves), default=0)
    wait_p95 = float(wait["95%"]) if wait else 0

    check = json.loads((RESULTS / f"{name}-check.json").read_text())
    lost = check["lost: still queued or running"]
    double = check["tool calls run more than once"]
    over = check["organizations past their daily token quota"]

    print(f"-- requests {requests}, failed {failed} ({100 * failed / max(requests, 1):.2f}%)")
    print(f"{verdict(worst_read <= 300)}  pages p95 under 0.3 s (slowest page: {worst_read / 1000:.2f}s)")
    print(f"{verdict(worst_save <= 800)}  saves p95 under 0.8 s (slowest: {worst_save / 1000:.2f}s)")
    print(f"{verdict(wait_p95 <= 5000)}  run starts within 5 s, p95 ({wait_p95 / 1000:.1f}s)")
    print(f"{verdict(failed <= requests * 0.005)}  under 0.5% failed")
    print(f"{verdict(lost == 0)}  no run lost ({lost})")
    print(f"{verdict(double == 0)}  no tool call run twice ({double})")
    print(f"{verdict(over == 0)}  no organization past its quota ({over})")
    print(f"runs: {check['runs by status']}; why failed: {check['why runs failed']}")
    errors = list(csv.DictReader(open(RESULTS / f"{name}_failures.csv")))
    for e in sorted(errors, key=lambda e: -int(e["Occurrences"]))[:4]:
        print(f"error x{e['Occurrences']}: {e['Name']}: {e['Error'][:80]}")
    queries = RESULTS / f"{name}-queries.txt"
    if queries.exists():
        print("-- database time by query (calls, mean ms, max ms, total s):")
        print(queries.read_text(encoding="utf-8", errors="replace").strip())
    resources = RESULTS / f"{name}-resources.txt"
    if resources.exists():
        print(resources.read_text(encoding="utf-8", errors="replace").strip())


if __name__ == "__main__":
    main()
