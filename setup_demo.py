import os
from secrets import token_hex

keys = [
    "POSTGRES_PASSWORD",
    "ANALYST_DB",
    "FINANCE_DB",
    "ANALYST_TOKEN",
    "FINANCE_TOKEN",
]
with os.fdopen(os.open(".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
    for key in keys:
        val = token_hex(24)
        print(key + "=" + val, file=f)
        if key.endswith("TOKEN"):
            print(key, val)
