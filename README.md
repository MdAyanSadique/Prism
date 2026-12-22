# Prism

[![Verify and package](https://github.com/MdAyanSadique/Prism/actions/workflows/check.yml/badge.svg)](https://github.com/MdAyanSadique/Prism/actions/workflows/check.yml)

Ask a sales question in plain English, then inspect the SQL and see how Prism calculated the answer. The demo runs locally on **12,000 synthetic orders** with separate Analyst and Finance permissions.

**FastAPI · PostgreSQL · Redis · React · SQLGlot · Ollama**

![Monthly revenue dashboard with an interactive trend, peak month and month-over-month change](docs/dashboard.png)

## Follow a query from question to result

> What was the total revenue from Electronics in the West during March 2025?

Prism returns **₹1,17,298** for the demo data. This query uses two joins and three bound filters. The Trace tab shows that local rules handled the request in Hybrid mode. Run it twice within two minutes to see Redis skip the second database call.

![Query trace showing the planner, read permissions, Redis result and PostgreSQL cost](docs/trace.png)

## Quick start

Install Git, Python 3.11 or 3.12 and Docker Desktop with Linux containers. The Compose project uses port 8010 and volumes named for prismlab.

```powershell
git clone https://github.com/MdAyanSadique/Prism.git
cd Prism
python setup_demo.py
docker compose up -d --build --wait
docker compose ps
```

Save the two printed keys privately. Setup creates .env once and deliberately refuses to overwrite it. Open http://localhost:8010 and paste only the Analyst key. API documentation lives at /docs. The Examples dropdown works offline after the build. Try **Orders by category in North** and inspect SQL and Trace. Sign out and try **Profit by region** under each role.

For full Hybrid mode, start the model server and pull the weights. The separate volume means this may download about 1.9 GB again.

```powershell
docker compose --profile ai up -d
docker compose exec ollama ollama pull qwen2.5:3b
docker compose exec api python evaluate.py
```

Select Hybrid and try **How much did we sell each month?** Inspect Trace for the actual planner. To stop and preserve the data, run `docker compose --profile ai down`. If startup fails, inspect `docker compose logs api db`. Existing PostgreSQL volumes only run init.sql on first initialization.

## How it works

```mermaid
flowchart TD
  UI[React] --> API[FastAPI and role key]
  API --> P{Planner}
  P --> R[Fixed phrases or explicit filters]
  P --> M[Ollama and rule checks]
  R --> V[Typed plan and role policy]
  M --> V
  V --> C[SQL compiler and SQLGlot checks]
  C --> K{Redis result hit?}
  K -->|Yes| A[Record event and return rows]
  K -->|No| E[Read-only EXPLAIN and cost check]
  E --> D[PostgreSQL execution]
  D --> F[Cache for 120 seconds]
  F --> A
```

- **Data.** Each order references one region and one category by foreign key. The reporting view restricts columns. Dimension keys are unique so joins cannot duplicate orders. A monthly total needs no joins. A category breakdown within one region needs both dimensions.
- **Planning.** The model returns a Pydantic object. A constrained compiler selects expressions, groups, joins and ordering. User filter values are bound separately. SQLGlot inspects the compiler output. There is no raw SQL input endpoint. The compiler accepts one metric, one optional grouping, a maximum of 12 rows and the 2025 dataset.
- **Access.** The authorization header selects a database login via a server-side role mapping. The analyst lacks the profit column grant even for direct queries. Both roles use read-only transactions with a 2.5-second statement timeout. A configurable PostgreSQL cost ceiling defaults to 5,000 planner units. Planner cost is an estimate, not milliseconds.
- **Cache.** Keys include schema version, role and canonical plan. Policy runs before lookup. Only database rows are cached. Ollama inference may still run before a cache hit. A fixed window limits each role to 30 query attempts per minute.
- **Observability.** POST /api/query takes question and engine (examples or ollama). GET /api/me identifies the role. GET /api/activity returns the latest 100 attempts for that role. Trace distinguishes requested mode from actual planner, including rule corrections. Total server time excludes final logging. Requests rejected before the handler do not appear in Activity.

## Reproduce the measurements

The live score below covers the **2.0 hybrid pipeline**, including rule-based corrections on a templated dataset. Version 2.1 changed ranking and grouped-filter handling. Its live score has yet to be measured.

Run against this disposable demo only. The tests below use Redis database 15. Benchmark commands write JSON to standard output and progress to standard error.

```powershell
docker compose exec -T -e REDIS_URL=redis://cache:6379/15 api python -m pytest -q -p no:cacheprovider
docker compose exec -T api python benchmark.py > compiler-local.json
docker compose exec -T api python cache_bench.py > cache-local.json
docker compose exec -T api python benchmark.py --live > hybrid-local.json
```

The last command needs the model and can take several minutes. Open the JSON summary even when a case fails. A nonzero exit code means one or more checks failed. The 10-prompt evaluate.py smoke test shares the compiler with its reference. Use benchmark.py for an independent calculation.

| Check | Observed in development | Evidence |
|---|---|---|
| Integration and unit suite | 32 passed, 2 dependency warnings | [pytest output](evidence/tests.txt) |
| Compiler | 108 of 108 matched a separate Python aggregation | [Reference plans and results](evidence/compiler.json) |
| Cache | 24 equivalent pairs, median 51.695 ms miss and 19.342 ms hit | [Paired timings](evidence/cache.json) |
| Live hybrid | 118/120 on version 2.0 (106/108 supported, 12/12 rejected) | 108 supported prompts plus 12 expected rejections |

**Method.** The reference reconstructs generated rows from the seed specification and aggregates in Python with decimal rounding. It shares the seed assumptions with SQL. The compiler suite supplies known plans, bypassing natural language. Live mode checks exact plan fields and answer equality for supported prompts, and counts explicit rejections separately from errors. The prompts are templated regression cases, not independently collected human questions.

Cache tests use 12 distinct questions under each role through FastAPI TestClient, including serialization, Redis and a fresh PostgreSQL connection on each miss. Each request is followed immediately by its repeat in a private cache namespace. The fixed order favors warm repeats. No model, browser, load generator or external network is included. Development used Linux, Python 3.12, PostgreSQL 16.2 and Redis 6.2.14 directly. Compose targets PostgreSQL 16 and Redis 7. Latencies vary.

GitHub Actions builds the stack, runs the tests and deterministic benchmarks, and uploads reports. Version tags also package an image. The workflow requires your own GitHub run to verify. No deployment is configured.

## Scope and limitations

Local portfolio demo only. Shared role keys, a mutable short history and one schema are unsuitable for sensitive data. The rule parser can miss unfamiliar entities, date ranges or paraphrases. Always review filters. Cache and logs require Redis. Permission changes should invalidate old cache entries. Further work includes individual identities, immutable audit storage, explicit clarification for ambiguous requests and a separate blind evaluation with independently authored prompts.
