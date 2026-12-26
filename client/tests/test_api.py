"""Offline contract tests. No live HTTP transport or console credentials."""

import io
import json
import os
import unittest
from unittest.mock import patch

import httpx
from rich.console import Console

from client import api, auth, display, main, menu
from client.config import Config, load_config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        for key in ("SPECTRE_TIMEOUT", "SPECTRE_API_URL"):
            os.environ.pop(key, None)

    def test_defaults(self):
        self.assertEqual(load_config(), Config("http://127.0.0.1:8000", 3))

    def test_overrides(self):
        os.environ.update(SPECTRE_API_URL="https://api.invalid/v1/", SPECTRE_TIMEOUT="1.25")
        self.assertEqual(load_config(), Config("https://api.invalid/v1", 1.25))

    def test_invalid_timeout(self):
        for value in ("", "-1", "0", "nan", "inf", "3601", "bad"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "SPECTRE_TIMEOUT"):
                os.environ["SPECTRE_TIMEOUT"] = value
                load_config()

    def test_invalid_url(self):
        for value in ("http://api.invalid", "ftp://localhost", "https://user@api.invalid",
                      "https://a.invalid?x", "https://a.invalid#x", "http://localhost:70000", ""):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "SPECTRE_API_URL"):
                os.environ["SPECTRE_API_URL"] = value
                load_config()


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.config = Config("http://127.0.0.1:8000", 2)
        self.enterContext(patch.object(main, "load_config", return_value=self.config))
        self.enterContext(patch.dict(os.environ, SPECTRE_MOCK_LOGIN="0"))
        self.output = io.StringIO()
        console = Console(file=self.output, width=100, color_system=None)
        for module in (main, auth, display, menu):
            self.enterContext(patch.object(module, "console", console))
        self.input = self.enterContext(patch.object(console, "input", side_effect=[]))
        self.hidden = self.enterContext(patch.object(auth.getpass, "getpass", return_value="dummy-only"))
        self.requests = []
        self.replies = []
        client = self.enterContext(httpx.Client(trust_env=False, transport=httpx.MockTransport(self.respond)))
        # The production functions pass trust_env per request. Client takes it at construction.
        def send(method, url, **kwargs):
            self.assertFalse(kwargs.pop("trust_env"))
            return client.request(method, url, **kwargs)

        self.enterContext(patch.object(httpx, "get", lambda url, **kw: send("GET", url, **kw)))
        self.enterContext(patch.object(httpx, "post", lambda url, **kw: send("POST", url, **kw)))

    def respond(self, request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def test_health(self):
        self.replies = [httpx.Response(200, json=dict(status="online", version="0.1.0", name="Observer"))]
        self.assertEqual(api.get_version(self.config), "0.1.0")
        req, = self.requests
        self.assertEqual((req.method, str(req.url)), ("GET", self.config.api_url + "/health"))
        self.assertEqual(req.extensions["timeout"]["connect"], 2)

    def test_invalid_health(self):
        for data in ([], {"status": "ok"}, {"status": "online", "version": " "}):
            self.replies = [httpx.Response(200, json=data)]
            with self.subTest(data=data), self.assertRaises(ValueError):
                api.get_version(self.config)

    def test_http_failure(self):
        self.replies = [httpx.Response(503)]
        self.input.side_effect = ["0"]
        self.assertEqual(main.main(), 1)
        self.assertIn("/health", self.output.getvalue())

    def test_offline_retry(self):
        self.replies = [httpx.ConnectError("offline"), httpx.ReadTimeout("timeout")]
        self.input.side_effect = ["1", "0"]
        self.assertEqual(main.main(), 1)
        self.assertEqual(self.output.getvalue().count("OFFLINE"), 2)

    def test_login_retry(self):
        self.replies = [httpx.Response(401), httpx.Response(204)]
        self.input.side_effect = ["demo", "demo"]
        self.assertTrue(auth.sign_in(self.config))
        self.assertEqual(len(self.requests), 2)
        req = self.requests[-1]
        self.assertEqual((req.method, req.url.path), ("POST", "/mock/login"))
        self.assertEqual(json.loads(req.content)["username"], "demo")
        self.assertNotIn("dummy-only", self.output.getvalue())

    def test_login_network_error(self):
        self.input.side_effect = ["demo", ""]
        self.replies = [httpx.ConnectError("offline")]
        self.assertFalse(auth.sign_in(self.config))
        self.assertIn("Ошибка сети", self.output.getvalue())

    def test_login_cancel(self):
        self.input.side_effect = [""]
        self.assertFalse(auth.sign_in(self.config))
        self.hidden.assert_not_called()
        self.assertFalse(self.requests)

    def test_remote_login_blocked(self):
        self.assertFalse(auth.sign_in(Config("https://api.invalid", 2)))
        self.assertFalse(self.requests)
        self.hidden.assert_not_called()
