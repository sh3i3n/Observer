"""Shared HTTP checks on a private local port and a rollback-only transaction."""

import json
import socket
import threading
import time
from http.client import HTTPConnection
from unittest.mock import patch

import uvicorn

from server.database import get_engine


def make_request(port):
    def request(method, path, expected, data=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        client = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            client.request(method, path, json.dumps(data) if data is not None else None, headers)
            response = client.getresponse()
            body = response.read()
            if response.status != expected:
                raise AssertionError(f"{path}: expected {expected}, got {response.status}")
            print("OK", method, path, response.status)
            if expected == 204 and body:
                raise AssertionError("Unexpected response body")
            return json.loads(body) if body else {}
        finally:
            client.close()

    return request


def run_check(exercise):
    with get_engine().connect() as connection, socket.socket() as sock:
        transaction = connection.begin()
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config("server.main:app", log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        # All route sessions join this test's transaction. No commits escape it.
        with patch("server.auth.get_engine", return_value=connection):
            try:
                thread.start()
                for _ in range(200):
                    if server.started:
                        break
                    time.sleep(0.05)
                if not server.started:
                    raise RuntimeError("Test server failed to start")
                exercise(sock.getsockname()[1], connection)
            finally:
                server.should_exit = True
                thread.join(5)
                transaction.rollback()
    print("OK  test transaction rolled back")
