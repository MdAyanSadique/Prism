"""Reference aggregation is intentionally independent of the SQL compiler."""

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import json
import math
import os
import statistics
import time

from main import execute
from plan import Plan, compile_query, interpret


def seed():
    for i in range(1, 12001):
        yield dict(
            month=(date(2025, 1, 1) + timedelta(days=i % 365)).isoformat()[:7],
            region=["North", "South", "East", "West"][i * 17 % 13 % 4],
            category=["Electronics", "Home", "Sports", "Apparel", "Books"][
                i * 7 % 19 % 5
            ],
            revenue=300 + i * 137 % 3600 + i % 365 * 4,
            profit=60 + i * 29 % 232,
        )


DATA = list(seed())


def reference(p):
    buckets = defaultdict(list)
    filters = {
        k: getattr(p, k)
        for k in ("month", "region", "category")
        if getattr(p, k) != "all"
    }
    for row in DATA:
        if all(row[k] == v for k, v in filters.items()):
            buckets[row.get(p.group, "Total")].append(row)
    result = []
    for name, items in buckets.items():
        if p.metric == "orders":
            value = len(items)
        elif p.metric == "average order value":
            value = float(
                (Decimal(sum(x["revenue"] for x in items)) / len(items)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            )
        else:
            value = sum(x[p.metric] for x in items)
        result.append([name, value])
    result.sort(key=lambda x: x[0] if p.group == "month" else (-x[1], x[0]))
    return result[: p.limit]


def cases():
    defaults = dict(month="all", category="all", region="all", limit=12)
    for metric in ["revenue", "orders", "profit", "average order value"]:
        for group in ["total", "month", "category", "region"]:
            for template, options in [
                ("Show me {}.", {}),
                ("Calculate {} for East.", dict(region="East")),
                ("Report {} in April 2025.", dict(month="2025-04")),
                ("Give me {} for Home.", dict(category="Home")),
                (
                    "What was {} for Apparel in North?",
                    dict(category="Apparel", region="North"),
                ),
                (
                    "Show {} in South for Books during October 2025.",
                    dict(category="Books", region="South", month="2025-10"),
                ),
            ]:
                phrase = metric + (" by " + group if group != "total" else "")
                yield (
                    template.format(phrase),
                    Plan(metric=metric, group=group, **(defaults | options)),
                )
        for n in (1, 2, 3):
            yield (
                f"Rank the top {n} categories by {metric} in West.",
                Plan(
                    metric=metric,
                    group="category",
                    **(defaults | dict(region="West", limit=n)),
                ),
            )
    for prompt in [
        "Show sales in 2022",
        "Orders in 2026",
        "Revenue from 2024",
        "Show monthly profit for 2020",
        "Median revenue",
        "Sales last week",
        "Revenue excluding South",
        "Sales by month and region",
        "Show bottom 2 regions by orders",
        "Show quarterly profit",
        "Orders between May and June",
        "Sales growth by category",
    ]:
        yield prompt, None


def timing(samples):
    return (
        dict(
            n=len(samples),
            median_ms=round(statistics.median(samples), 3),
            p95_ms=round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 3),
        )
        if samples
        else {}
    )


def run(live):
    results = []
    for q, expected in cases():
        if expected is None and not live:
            continue
        trace = {}
        start = time.perf_counter()
        row = {
            "prompt": q,
            "expected": expected.model_dump() if expected else None,
            "passed": False,
        }
        try:
            plan = interpret(q, "ollama", trace) if live else expected
            row["actual"] = plan.model_dump()
            if plan.metric == "unsupported":
                row["passed"] = expected is None
            else:
                data = execute("finance", *compile_query(plan, "finance"))
                elapsed = 1000 * (time.perf_counter() - start)
                row["execution_ms"] = round(elapsed, 3)
                row["answer_match"] = expected is not None and data == reference(
                    expected
                )
                row["passed"] = row["answer_match"] and plan == expected
        except Exception as exc:
            row["error"] = type(exc).__name__
        row.update(trace)
        results.append(row)
        print(
            ("PASS" if row["passed"] else "FAIL"),
            q,
            flush=True,
            file=__import__("sys").stderr,
        )
    summary = {
        "mode": "live hybrid" if live else "compiler only",
        "model": os.environ["MODEL"] if live else None,
        "routes": dict(Counter(r.get("route", "reference") for r in results)),
        "errors": sum("error" in r for r in results),
        "successful_execution_timing": timing(
            [r["execution_ms"] for r in results if r["passed"] and "execution_ms" in r]
        ),
    }
    for label, positive in [("supported", True), ("rejections", False)]:
        part = [r for r in results if bool(r["expected"]) == positive]
        summary[label] = dict(passed=sum(r["passed"] for r in part), total=len(part))
    print(json.dumps(dict(summary=summary, cases=results), indent=2))
    return all(r["passed"] for r in results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use the hybrid planner including local Ollama",
    )
    raise SystemExit(0 if run(parser.parse_args().live) else 1)
