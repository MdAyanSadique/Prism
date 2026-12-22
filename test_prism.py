import itertools

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from main import app, cache, connect, tokens
from plan import Plan, compile_query, interpret

client = TestClient(app)


def headers(role):
    return {"Authorization": "Bearer " + tokens[role]}


def ask(question, role="analyst", engine="examples"):
    return client.post(
        "/api/query",
        headers=headers(role),
        json={"question": question, "engine": engine},
    )


@pytest.mark.parametrize(
    "metric,group",
    list(
        itertools.product(
            ["revenue", "profit", "orders", "average order value"],
            ["total", "month", "region", "category"],
        )
    ),
)
def test_combinations(metric, group):
    p = Plan(
        metric=metric,
        group=group,
        month="2025-02",
        region="South",
        category="Books",
        limit=3,
    )
    sql, args = compile_query(p, "finance")
    assert "South" not in sql and args == ["2025-02", "South", "Books"]
    with connect("finance") as db:
        assert 0 < len(db.execute(sql, args).fetchall()) <= 3


@pytest.mark.parametrize(
    "bad",
    [
        {"limit": 13},
        {"month": "2026-02"},
        {"group": "id"},
        {"sql": "SELECT 1"},
        {"region": "Unknown"},
        {"metric": "salary"},
    ],
)
def test_schema(bad):
    with pytest.raises(ValueError):
        Plan.model_validate(interpret("Revenue", "examples").model_dump() | bad)


def test_rbac():
    assert client.get("/api/me").status_code == 401
    assert (
        client.get(
            "/api/activity", headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/query",
            headers=headers("analyst"),
            json={"question": "Profit", "role": "finance"},
        ).status_code
        == 422
    )
    assert ask("Profit", "finance").status_code == 200
    assert ask("Profit").status_code == 403
    assert (
        client.get("/api/activity", headers=headers("analyst")).json()[0]["status"]
        == "denied"
    )


@pytest.mark.parametrize("role", ["analyst", "finance"])
def test_db(role):
    with connect(role) as db:
        assert db.execute("SHOW transaction_read_only").fetchone()[0] == "on"
        assert not db.execute(
            "SELECT has_table_privilege(current_user,'reporting.sales','UPDATE')"
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("SELECT revenue FROM public.orders")
    if role == "analyst":
        with connect(role) as db, pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("SELECT profit FROM reporting.sales")


def test_cache():
    for role in tokens:
        cache.delete(
            "v2:" + role + ":" + interpret("Orders", "examples").model_dump_json()
        )
    for role in tokens:
        a = ask("Orders", role).json()
        assert a["data"] == [["Total", 12000]] and a["event"]["status"] == "executed"
        assert ask("Orders", role).json()["event"]["status"] == "cached"


def test_ollama(monkeypatch):
    plan = interpret("Orders by region in South", "examples").model_dump_json()

    def fake(*args, **kwargs):
        return httpx.Response(
            200,
            request=httpx.Request("POST", "http://model"),
            json={"message": {"content": plan}},
        )

    monkeypatch.setattr(httpx, "post", fake)
    assert ask("Count transactions in the south", engine="ollama").json()["data"] == [
        ["Total", 2769]
    ]
    plan = interpret("profit", "examples").model_dump_json()
    assert ask("margin", engine="ollama").status_code == 403
    plan = "invalid"
    assert ask("???", engine="ollama").status_code == 422


def test_three_filters():
    r = ask(
        "What was the total revenue from Electronics in the West during March 2025?",
        engine="ollama",
    ).json()
    assert r["data"] == [["Total", 117298]]
    assert r["event"]["route"] == "rules"
    assert r["sql"].count("JOIN") == 2
    assert r["args"] == ["2025-03", "West", "Electronics"]


def test_join_selection():
    for q, n in [
        ("Revenue", 0),
        ("Revenue by month", 0),
        ("Revenue by region", 1),
        ("Orders by category in West", 2),
    ]:
        assert compile_query(interpret(q, "examples"), "analyst")[0].count("JOIN") == n


def test_budget(monkeypatch):
    from main import execute, OverBudget

    monkeypatch.setenv("PRISM_COST_LIMIT", "0")
    with pytest.raises(OverBudget):
        execute("analyst", *compile_query(interpret("Orders", "examples"), "analyst"))


def test_reference_suite():
    from benchmark import cases

    items = list(cases())
    assert len(set(q for q, _ in items)) == 120
    assert sum(p is None for q, p in items) == 12


def test_planner_routes(monkeypatch):
    def fake(*args, **kwargs):
        return httpx.Response(
            200,
            request=httpx.Request("POST", "http://model"),
            json={
                "message": {
                    "content": interpret(
                        "Revenue by month", "examples"
                    ).model_dump_json()
                }
            },
        )

    monkeypatch.setattr(httpx, "post", fake)
    assert ask("Revenue").json()["event"]["route"] == "examples"
    event = ask("How much did we sell?", engine="ollama").json()["event"]
    assert event["route"] == "ollama" and event["adjusted"]
    assert ask("Revenue in 2023", engine="ollama").status_code == 422
