import hashlib
import json
import os
import secrets
import time
from typing import Literal

import httpx
import psycopg
import redis
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from plan import compile_query, interpret

app = FastAPI(title="Prism Analytics")
PREFIX = ""
cache = redis.Redis.from_url(
    os.environ["REDIS_URL"], decode_responses=True, socket_timeout=3
)
tokens = {role: os.environ[role.upper() + "_TOKEN"] for role in ("analyst", "finance")}
if len(set(tokens.values())) != 2 or min(map(len, tokens.values())) < 32:
    raise RuntimeError("Generate separate demo credentials")


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=400)
    engine: Literal["examples", "ollama"] = "examples"


def authenticate(authorization: str = Header(default="")):
    for role, token in tokens.items():
        if secrets.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
            return role
    raise HTTPException(401, "Invalid access key")


def connect(role):
    return psycopg.connect(
        host=os.environ["PGHOST"],
        dbname="prism",
        user=role,
        password=os.environ[role.upper() + "_DB"],
        connect_timeout=4,
    )


class OverBudget(Exception):
    pass


def execute(role, sql, args, trace=None):
    with connect(role) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = '2500ms'")
        db.execute("SET LOCAL search_path = pg_catalog")
        estimate = db.execute("EXPLAIN (FORMAT JSON) " + sql, args).fetchone()[0][0][
            "Plan"
        ]
        if trace is not None:
            trace["cost"] = estimate["Total Cost"]
        if estimate["Total Cost"] > float(os.getenv("PRISM_COST_LIMIT", "5000")):
            raise OverBudget()
        rows = db.execute(sql, args).fetchall()
        return [
            [
                row[0] if len(row) > 1 else "Total",
                float(row[-1]) if row[-1] is not None else None,
            ]
            for row in rows
        ]


@app.get("/api/me")
def me(role=Depends(authenticate)):
    return {"role": role, "model": os.environ["MODEL"]}


@app.get("/api/activity")
def activity(role=Depends(authenticate)):
    try:
        return [json.loads(x) for x in cache.lrange(PREFIX + "history:" + role, 0, 99)]
    except redis.RedisError:
        raise HTTPException(503, "Activity unavailable")


@app.post("/api/query")
def query(body: Question, role=Depends(authenticate)):
    start = time.perf_counter()
    record = dict(
        at=int(time.time() * 1000),
        role=role,
        engine=body.engine,
        status="error",
        fingerprint=hashlib.sha256(body.question.encode()).hexdigest()[:16],
    )
    try:
        bucket = PREFIX + "rate:" + role + ":" + str(int(time.time()) // 60)
        if cache.pipeline().incr(bucket).expire(bucket, 120).execute()[0] > 30:
            record["status"] = "limited"
            raise HTTPException(
                429, "30 queries per minute per role. Try again shortly."
            )
        mark = time.perf_counter()
        plan = interpret(body.question, body.engine, record)
        record["planning_ms"] = round((time.perf_counter() - mark) * 1000, 2)
        if plan.metric == "unsupported":
            record["status"] = "unsupported"
            raise HTTPException(
                422, "Use one metric and one grouping from the 2025 retail data."
            )
        sql, args = compile_query(plan, role)
        record.update(metric=plan.metric, group=plan.group)
        key = PREFIX + "v2:" + role + ":" + plan.model_dump_json()
        mark = time.perf_counter()
        cached = cache.get(key)
        record["cache_ms"] = round((time.perf_counter() - mark) * 1000, 2)
        if cached is None:
            mark = time.perf_counter()
            rows = execute(role, sql, args, record)
            record["database_ms"] = round((time.perf_counter() - mark) * 1000, 2)
            cache.setex(key, 120, json.dumps(rows))
        else:
            rows = json.loads(cached)
        record.update(status="cached" if cached else "executed", rows=len(rows))
        result = dict(plan=plan, sql=sql, args=args, data=rows)
    except OverBudget:
        record["status"] = "over budget"
        raise HTTPException(422, "Estimated query cost exceeds the configured limit.")
    except PermissionError:
        record["status"] = "denied"
        raise HTTPException(403, "This metric requires Finance access.")
    except (ValueError, KeyError, TypeError):
        record["status"] = "unsupported"
        raise HTTPException(
            422,
            "Could not validate the query. Check the filters or try a suggested phrase.",
        )
    except httpx.HTTPError:
        raise HTTPException(
            503, "Ollama unavailable. Check the model download or use Examples."
        )
    except (psycopg.Error, redis.RedisError):
        raise HTTPException(503, "Database or cache unavailable.")
    finally:
        record["ms"] = round((time.perf_counter() - start) * 1000, 1)
        history = PREFIX + "history:" + role
        try:
            cache.pipeline().lpush(history, json.dumps(record)).ltrim(
                history, 0, 99
            ).execute()
        except redis.RedisError:
            raise HTTPException(503, "Audit store unavailable.")
    return {**result, "event": record}


if os.path.isdir("web/dist"):
    app.mount("/", StaticFiles(directory="web/dist", html=True), name="web")
