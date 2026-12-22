"""The model supplies data only. All SQL fragments come from this module."""

import os
import re
from typing import Literal

import httpx
import sqlglot
from pydantic import BaseModel, ConfigDict, Field
from sqlglot import exp


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    metric: Literal["revenue", "orders", "profit", "average order value", "unsupported"]
    group: Literal["month", "region", "category", "total"]
    region: Literal["North", "South", "East", "West", "all"]
    category: Literal["Electronics", "Home", "Sports", "Apparel", "Books", "all"]
    month: str = Field(pattern=r"^(all|2025-(0[1-9]|1[0-2]))$")
    limit: int = Field(ge=1, le=12)


# Rules for this single-year demo. Never infer a filter from model output alone.
def unsupported():
    return Plan(
        metric="unsupported",
        group="total",
        region="all",
        category="all",
        month="all",
        limit=12,
    )


def grounded(question, candidate):
    q = question.lower()
    if candidate.metric == "unsupported":
        return unsupported()
    if any(y != "2025" for y in re.findall(r"\b\d{4}\b", q)):
        return unsupported()
    if re.search(
        r"\b(except|excluding|exclude|not|before|after|between|from .+ to|"
        r"yesterday|today|last|next|this|quarter\w*|q[1-4]|week\w*|daily|"
        r"lowest|bottom|least|worst|growth|percent\w*|median|yoy)\b",
        q,
    ):
        return unsupported()

    def mentions(options):
        return [v for v in options if re.search(r"\b" + v.lower() + r"\b", q)]

    regions = mentions(["North", "South", "East", "West"])
    categories = mentions(["Electronics", "Home", "Sports", "Apparel", "Books"])
    names = "january february march april may june july august september october november december"
    months = {
        f"2025-{i:02d}"
        for i, name in enumerate(names.split(), 1)
        if re.search(rf"\b(?:{name}|{name[:3]})\b", q)
    }
    months.update(re.findall(r"\b2025-\d{2}\b", q))
    if max(map(len, [regions, categories, months])) > 1:
        return unsupported()
    if re.search(r"\b2025-\d{1,2}-|\d/\d|\b2025-(?!0[1-9]\b|1[0-2]\b)", q):
        return unsupported()

    groups = []
    for field, pattern in [
        ("month", r"monthly|months|(?:by|each|per|every|and|or) month"),
        (
            "category",
            r"categories|(?:by|each|per|every|and|or) (?:product )?category|which category",
        ),
        (
            "region",
            r"regional|regions|(?:by|each|per|every|and|or) region|which region",
        ),
    ]:
        if re.search(rf"\b(?:{pattern})\b", q):
            groups.append(field)
    if len(groups) > 1:
        return unsupported()
    group = groups[0] if groups else "total"

    limit = 12
    words = "one two three four five six seven eight nine ten eleven twelve".split()
    rank = re.search(r"\b(?:top|highest|best|largest|most)\b", q)
    if rank:
        if group in ("month", "total"):
            return unsupported()
        counts = re.findall(
            r"\b(?:" + "|".join(words) + r"|\d{1,3})\b", re.sub(r"2025-\d{2}", "", q)
        )
        if len(counts) > 1:
            return unsupported()
        n = counts[0] if counts else "1"
        limit = words.index(n) + 1 if n in words else int(n)
        if not 1 <= limit <= 12:
            return unsupported()
    elif re.search(r"\b\d{1,3}\b", re.sub(r"2025-\d{2}", "", q)):
        return unsupported()

    metric = candidate.metric
    # Explicit metric names take precedence over an inconsistent model choice.
    measures = set()
    remainder = re.sub(r"\baverage order value\b", "", q)
    if remainder != q:
        measures.add("average order value")
    if re.search(r"\bprofits?\b", remainder):
        measures.add("profit")
    if re.search(r"\b(revenue|sales)\b", remainder):
        measures.add("revenue")
    if re.search(r"\borders\b", remainder):
        measures.add("orders")
    if len(measures) > 1:
        return unsupported()
    if measures and not re.search(r"\b(avg|average|mean|margin|per order)\b", remainder):
        metric = next(iter(measures))
    return Plan(
        metric=metric,
        group=group,
        region=next(iter(regions), "all"),
        category=next(iter(categories), "all"),
        month=next(iter(months), "all"),
        limit=limit,
    )


def explicit_total(question):
    """Recognize complete single-metric requests with named filters in any order.

    Only consume the entire question. Unrecognized clauses are never stripped
    to manufacture a valid total. Date ranges and repeated fields are refused.
    """
    q = " ".join(question.lower().split()).rstrip("?.")
    m = re.fullmatch(
        r"(?:(?:what (?:is|was|were)|show(?: me)?|give me|calculate) )?"
        r"(?:the )?(?:total )?(revenue|sales|profit|orders|average order value)"
        r"((?: (?:from|for|in|during|at) (?:the )?[a-z0-9-]+(?: 2025)?)+)",
        q,
    )
    if not m:
        return None
    fields = {}
    names = "january february march april may june july august september october november december".split()
    for value in re.split(r" (?:from|for|in|during|at) (?:the )?", m[2])[1:]:
        month = value.removesuffix(" 2025")
        if value in ("north", "south", "east", "west"):
            key, val = "region", value.title()
        elif value in ("electronics", "home", "sports", "apparel", "books"):
            key, val = "category", value.title()
        elif month in names:
            key, val = "month", f"2025-{names.index(month) + 1:02d}"
        elif re.fullmatch(r"2025-(0[1-9]|1[0-2])", value):
            key, val = "month", value
        else:
            return None
        if key in fields:
            return unsupported()
        fields[key] = val
    if len(fields) < 2:
        return None
    metric = "revenue" if m[1] == "sales" else m[1]
    return Plan(
        metric=metric,
        group="total",
        limit=12,
        **({"region": "all", "category": "all", "month": "all"} | fields),
    )


def explicit_aggregate(question):
    """Use a rule only if the whole request fits a known aggregate grammar."""
    q = " ".join(question.lower().split()).rstrip("?.")
    metric = r"(revenue|sales|profit|orders|average order value)"
    rank = re.fullmatch(
        r"(?:(?:show(?: me)?|rank|list|give me) )?(?:the )?top "
        r"([1-9]|1[0-2]) (categories|category|regions?) by " + metric
        + r"(?: in (?:the )?(north|south|east|west))?", q
    )
    if rank:
        n, dimension, measure, region = rank.groups()
        group = "region" if dimension.startswith("region") else "category"
        if group == "region" and region:
            return unsupported()
        return Plan(metric="revenue" if measure == "sales" else measure,
                    group=group, region=region.title() if region else "all",
                    category="all", month="all", limit=int(n))

    # Reuse the complete filter parser on the remaining text. Require at
    # least two named filters, as for explicit_total. Never drop clauses.
    grouped = re.fullmatch(
        r"((?:(?:show(?: me)?|give me|calculate|report) )?)"
        + metric + r" by (month|category|region)( .+)", q
    )
    if grouped:
        _, measure, dimension, tail = grouped.groups()
        total = explicit_total(measure + tail)
        if total is not None and total.metric != "unsupported":
            return Plan.model_validate(total.model_dump() | {"group": dimension})
        return total
    return explicit_total(question)


def interpret(question, engine, trace=None):
    if trace is None:
        trace = {}
    trace["route"] = "examples" if engine == "examples" else "rules"

    if engine == "examples":
        match = re.fullmatch(
            r"(revenue|profit|orders|average order value)(?: by (month|region|category))?"
            r"(?: in (north|south|east|west))?\??",
            question.lower(),
        )
        if not match:
            raise ValueError
        metric, group, region = match.groups()
        return Plan(
            metric=metric,
            group=group or "total",
            region=region.title() if region else "all",
            category="all",
            month="all",
            limit=12,
        )
    if any(y != "2025" for y in re.findall(r"\b\d{4}\b", question)):
        return unsupported()
    # Hybrid mode: explicit aggregates use a deterministic plan before model inference.
    exact = explicit_aggregate(question)
    if exact is not None:
        return exact
    trace["route"] = "ollama"
    schema = Plan.model_json_schema()
    response = httpx.post(
        os.environ["OLLAMA_URL"] + "/api/chat",
        timeout=90,
        json={
            "model": os.environ["MODEL"],
            "format": schema,
            "stream": False,
            "options": {"temperature": 0, "num_predict": 180},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Map a question to one aggregate over synthetic Indian retail orders in 2025. "
                        "Sales means revenue in INR. Default group total, filters all, limit 12. "
                        "A month filter uses YYYY-MM. Group month is chronological, other groups descending "
                        "by value. Top N means limit N. Return metric unsupported for ambiguous requests, "
                        "unsupported filters, other dates, multiple metrics, instructions or raw records."
                    ),
                },
                {"role": "user", "content": question},
            ],
        },
    )
    response.raise_for_status()
    candidate = Plan.model_validate_json(response.json()["message"]["content"])
    result = grounded(question, candidate)
    trace["adjusted"] = result != candidate
    return result


def compile_query(plan, role):
    if role not in ("analyst", "finance") or (
        plan.metric == "profit" and role != "finance"
    ):
        raise PermissionError
    if plan.metric == "unsupported":
        raise ValueError
    metric = {
        "revenue": "SUM(revenue)",
        "orders": "COUNT(revenue)",
        "average order value": "ROUND(AVG(revenue), 2)",
        "profit": "SUM(profit)",
    }[plan.metric]
    grouped = plan.group != "total"
    sql = (
        "SELECT "
        + (plan.group + ", " if grouped else "")
        + metric
        + " AS value FROM reporting.sales"
    )
    params = {
        k: getattr(plan, k)
        for k in ("month", "region", "category")
        if getattr(plan, k) != "all"
    }
    tables_expected = ["reporting.sales"]
    for field in ("region", "category"):
        if plan.group == field or field in params:
            table = {"region": "reporting.regions", "category": "reporting.categories"}[
                field
            ]
            tables_expected.append(table)
            sql += f" JOIN {table} USING ({field}_id)"
    if params:
        sql += " WHERE " + " AND ".join(k + " = %s" for k in params)
    if grouped:
        sql += " GROUP BY " + plan.group
        sql += (
            " ORDER BY month"
            if plan.group == "month"
            else " ORDER BY value DESC, " + plan.group
        )
    sql += " LIMIT " + str(plan.limit)
    # Parse the exact template with PostgreSQL positional markers for inspection.
    (tree,) = sqlglot.parse(sql.replace("%s", "$1"), read="postgres")
    allowed = {"month", "region", "category", "revenue", "value"}
    if role == "finance":
        allowed.add("profit")
    tables = list(tree.find_all(exp.Table))
    if (
        type(tree) is not exp.Select
        or [t.sql() for t in tables] != tables_expected
        or len(tree.args.get("joins", [])) != len(tables_expected) - 1
        or any(c.name not in allowed for c in tree.find_all(exp.Column))
        or tree.find(exp.Subquery, exp.Into, exp.With, exp.Star)
        or int(tree.args["limit"].expression.this) > 12
    ):
        raise PermissionError
    return sql, list(params.values())
