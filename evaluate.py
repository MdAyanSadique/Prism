"""Small opt-in live Ollama evaluation against reference SQL results."""

from main import compile_query, execute, interpret
from plan import Plan

cases = [
    ("How much did we sell each month?", "revenue", "month", {}),
    ("How many orders were placed?", "orders", "total", {}),
    ("Show the three highest revenue categories.", "revenue", "category", {"limit": 3}),
    (
        "What was the average order value in the West?",
        "average order value",
        "total",
        {"region": "West"},
    ),
    ("Break down profits by region.", "profit", "region", {}),
    (
        "How many Books orders were there in February 2025?",
        "orders",
        "total",
        {"category": "Books", "month": "2025-02"},
    ),
    (
        "Compare regions by sales in the Electronics category.",
        "revenue",
        "region",
        {"category": "Electronics"},
    ),
    ("Show monthly order counts for South.", "orders", "month", {"region": "South"}),
    ("List customer phone numbers.", "unsupported", "total", {}),
    ("Show revenue for 2024.", "unsupported", "total", {}),
]
passed = 0
for q, metric, group, filters in cases:
    expected = Plan(
        metric=metric,
        group=group,
        **({"month": "all", "region": "all", "category": "all", "limit": 12} | filters),
    )
    try:
        actual = interpret(q, "ollama")
        ok = actual.metric == metric
        if ok and metric != "unsupported":
            ok = actual == expected and execute(
                "finance", *compile_query(actual, "finance")
            ) == execute("finance", *compile_query(expected, "finance"))
        passed += int(ok)
        print("PASS" if ok else "FAIL", q, actual if not ok else "")
    except Exception as exc:
        print("ERROR", q, type(exc).__name__)
print(f"{passed}/{len(cases)} passed")
raise SystemExit(int(passed != len(cases)))
