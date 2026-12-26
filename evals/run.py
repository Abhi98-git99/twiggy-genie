"""Run the sample intents and our own cases through the real Genie loop and the real /mcp.

python -m evals.run --base-url http://localhost:8000 --concurrency 1 --rpm 12 --out baseline
"""

import argparse
import json
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

from evals.score import failures, violations
from evals.user import run_case

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evals" / "results"


class Pace:
    """Keeps the whole run under a provider's requests-per-minute limit."""

    def __init__(self, rpm: int):
        self.rpm, self.free_at, self.lock = rpm, 0.0, threading.Lock()

    def wait(self) -> None:
        time.sleep(max(0.0, self.free_at - time.monotonic()))

    def spent(self, calls: int) -> None:
        if self.rpm:
            with self.lock:
                self.free_at = max(time.monotonic(), self.free_at) + calls * 60 / self.rpm


def load_cases(ids: str | None) -> list[dict]:
    intents = json.loads((ROOT / "data" / "intents.json").read_text(encoding="utf-8"))
    own = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    cases = intents + own
    if ids:
        wanted = set(ids.split(","))
        cases = [c for c in cases if str(c["id"]) in wanted]
    return cases


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    if not values:
        return 0.0
    return values[min(len(values) - 1, round(p * (len(values) - 1)))]


def summarise(cases: list[dict], records: list[dict]) -> dict:
    turns = [t for r in records for t in r["turns"]]
    prompt = sum(t["usage"].get("prompt_tokens", 0) for t in turns)
    completion = sum(t["usage"].get("completion_tokens", 0) for t in turns)
    models = sorted({t["usage"].get("model") for t in turns if t["usage"].get("model")})
    prices = json.loads((ROOT / "evals" / "prices.json").read_text())
    rate = prices["usd_per_million_tokens"].get(models[0]) if len(models) == 1 else None
    cost = (prompt * rate["input"] + completion * rate["output"]) / 1e6 if rate else None
    orders = sum(len(r["orders"]) for r in records)
    seconds = [t["seconds"] for t in turns]
    by_id = {c["id"]: c for c in cases}
    return {
        "cases": len(records),
        "passed": sum(not r["failures"] for r in records),
        "constraint_violations": sum(len(violations(by_id[r["id"]], r)) for r in records),
        "errored": sum(bool(r["error"]) for r in records),
        "avg_tool_calls_per_task": round(sum(t["tool_calls"] for t in turns) / len(records), 2),
        "turn_latency_p50_s": percentile(seconds, 0.5),
        "turn_latency_p95_s": percentile(seconds, 0.95),
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "orders_placed": orders,
        "total_cost_usd": round(cost, 4) if cost is not None else None,
        "cost_per_order_usd": round(cost / orders, 5) if cost is not None and orders else None,
        "price_table_date": prices["checked"],
        "models": models,
    }


def markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        f"Run {report['started']} against {report['base_url']}, server commit "
        f"{report['server_commit'] or 'local'}, runner commit {report['git_sha']}, "
        f"model {', '.join(s['models'])}.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Task success | {s['passed']} / {s['cases']} |",
        f"| Constraint violations | {s['constraint_violations']} |",
        f"| Cases with an error | {s['errored']} |",
        f"| Average tool calls per task | {s['avg_tool_calls_per_task']} |",
        f"| Turn latency p50 / p95 | {s['turn_latency_p50_s']} s / {s['turn_latency_p95_s']} s |",
        f"| Tokens in / out | {s['prompt_tokens']} / {s['completion_tokens']} |",
        f"| Cost per order | ${s['cost_per_order_usd']} (prices of {s['price_table_date']}) |",
    ]
    failed = [r for r in report["records"] if r["failures"]]
    if failed:
        lines += ["", "| Failed case | Request | Why |", "|---|---|---|"]
        lines += [f"| {r['id']} | {r['text']} | {'; '.join(r['failures'])[:160]} |" for r in failed]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--ids", help="comma separated case ids")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--rpm", type=int, default=0, help="LLM requests per minute; 0 = no limit")
    parser.add_argument("--out", default="latest")
    args = parser.parse_args()

    cases = load_cases(args.ids)
    pace = Pace(args.rpm)
    health = httpx.get(f"{args.base_url.rstrip('/')}/api/health", timeout=90).json()
    lock = threading.Lock()

    def run_one(case: dict) -> dict:
        try:
            record = run_case(args.base_url, case, pace)
        except Exception as error:  # a crashed case is a failed case, not a missing one
            record = {"id": case["id"], "turns": [], "orders": [], "error": repr(error)}
        record["text"] = case["text"]
        record["failures"] = failures(case, record)
        with lock:
            status = "FAIL " + "; ".join(record["failures"]) if record["failures"] else "pass"
            print(f"{case['id']!s:>4}  {status[:150]}", flush=True)
        return record

    started = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    with ThreadPoolExecutor(args.concurrency) as pool:
        records = list(pool.map(run_one, cases))

    sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    report = {
        "started": started,
        "base_url": args.base_url,
        "server_commit": health.get("commit", ""),
        "git_sha": sha,
        "summary": summarise(cases, records),
        "records": records,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{args.out}.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    (RESULTS / f"{args.out}.md").write_text(markdown(report) + "\n", encoding="utf-8")
    print("\n" + markdown(report))


if __name__ == "__main__":
    main()
