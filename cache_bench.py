"""Paired requests through the ASGI app, with a temporary Redis namespace."""

import json
import secrets
import time

from fastapi.testclient import TestClient

import main
from benchmark import timing


def measure():
    namespace = "bench:" + secrets.token_hex(12) + ":"
    main.PREFIX = namespace
    pairs = []
    try:
        with TestClient(main.app) as client:
            for role, token in main.tokens.items():
                for metric in ["Revenue", "Orders", "Average order value"]:
                    for suffix in [
                        "",
                        " by month",
                        " by category in North",
                        " by region",
                    ]:
                        query = metric + suffix
                        pair = {"role": role, "question": query}
                        for status in ("executed", "cached"):
                            start = time.perf_counter()
                            response = client.post(
                                "/api/query",
                                headers={"Authorization": "Bearer " + token},
                                json={"question": query},
                            )
                            pair[status] = round(
                                (time.perf_counter() - start) * 1000, 3
                            )
                            response.raise_for_status()
                            body = response.json()
                            if body["event"]["status"] != status:
                                raise RuntimeError("Unexpected cache state")
                            if status == "executed":
                                reference = body["data"]
                            elif reference != body["data"]:
                                raise RuntimeError("Cache response mismatch")
                        pairs.append(pair)
    finally:
        for key in main.cache.scan_iter(match=namespace + "*"):
            main.cache.delete(key)
        main.PREFIX = ""
    summary = {k: timing([r[k] for r in pairs]) for k in ("executed", "cached")}
    print(json.dumps(dict(summary=summary, pairs=pairs), indent=2))


if __name__ == "__main__":
    measure()
