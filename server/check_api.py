"""Run with python server/check_api.py while the local server is running."""

import json
import sys
from urllib.request import urlopen


def check(base_url, path, expected):
    with urlopen(base_url + path, timeout=5) as response:
        data = json.load(response)
        if response.status != 200 or data != expected:
            raise AssertionError(f"{path}: HTTP {response.status}, got {data!r}")
        print(f"OK  {response.status}  {path}")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    base_url = f"http://127.0.0.1:{port}"

    check(base_url, "/health", {
        "status": "online",
        "version": "0.1.0",
        "name": "Observer",
    })
    check(base_url, "/", {"message": "Welcome to Observer"})
    check(base_url, "/info", {
        "project": "Observer",
        "developers": 2,
        "language": "Python",
        "database": "PostgreSQL",
        "development": True,
    })
    check(base_url, "/hello/Alex", {"message": "Hello, Alex!"})
