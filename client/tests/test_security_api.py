"""Test client policy only. HTTP calls, credentials and terminal input are mocked."""

import io
import logging
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import httpx
from rich.console import Console

from client import api, auth, display, main, menu
from client.config import Config


class BoundarySecurity(unittest.TestCase):
    def setUp(self):
        self.config = Config("http://127.0.0.1:8000", 1.25)
        self.marker = "synthetic-only-canary"
        self.out = io.StringIO()
        self.enterContext(redirect_stdout(self.out))
        self.enterContext(redirect_stderr(self.out))
        handler = logging.StreamHandler(self.out)
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        self.addCleanup(root.setLevel, root.level)
        root.setLevel(logging.DEBUG)
        console = Console(file=self.out, force_terminal=False, width=100, color_system=None)
        for module in (auth, display, main, menu):
            self.enterContext(patch.object(module, "console", console))
        self.input = self.enterContext(patch.object(console, "input", side_effect=[]))
        self.hidden = self.enterContext(patch.object(auth.getpass, "getpass", return_value=self.marker))
        self.get = self.enterContext(patch.object(httpx, "get", side_effect=AssertionError("GET")))
        self.post = self.enterContext(patch.object(httpx, "post", side_effect=AssertionError("POST")))
        self.enterContext(patch.dict(os.environ, SPECTRE_API_URL=self.config.api_url,
                                     SPECTRE_TIMEOUT="1.25", SPECTRE_MOCK_LOGIN="0"))

    def test_bad_config_stops_before_http_and_redacts(self):
        for url in ("http://api.invalid", "https://demo:" + self.marker + "@api.invalid",
                    "https://api.invalid/?key=" + self.marker):
            with self.subTest(url_type=url.split(":")[0]):
                os.environ["SPECTRE_API_URL"] = url
                self.assertEqual(main.main(), 2)
        self.get.assert_not_called()
        self.post.assert_not_called()
        self.assertNotIn(self.marker, self.out.getvalue())

    def test_remote_mock_login_blocked_before_prompt_and_post(self):
        for host in ("api.invalid", "127.0.0.1.demo.invalid", "localhost.demo.invalid"):
            config = Config("https://" + host, 1)
            self.assertFalse(auth.sign_in(config))
            with self.assertRaises(ValueError):
                auth.mock_login(config, "demo", self.marker)
        self.input.assert_not_called()
        self.hidden.assert_not_called()
        self.post.assert_not_called()

    def test_redirects_never_forward_login(self):
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code):
                self.post.reset_mock()
                self.post.side_effect = [httpx.Response(code, headers={"Location": "https://other.invalid"})]
                with self.assertRaises(ValueError):
                    auth.mock_login(self.config, "demo", self.marker)
                self.post.assert_called_once()
                self.assertEqual(self.post.call_args.args[0], self.config.api_url + "/mock/login")
                self.assertIs(self.post.call_args.kwargs["follow_redirects"], False)
                self.assertIs(self.post.call_args.kwargs["trust_env"], False)

    def test_rejected_login_hides_body_and_secret(self):
        self.input.side_effect = ["demo", ""]
        self.post.side_effect = [httpx.Response(403, text=self.marker)]
        self.assertFalse(auth.sign_in(self.config))
        self.post.assert_called_once()
        self.assertIn("Неверный", self.out.getvalue())
        self.assertNotIn(self.marker, self.out.getvalue())

    def test_login_timeout_no_automatic_resend(self):
        self.input.side_effect = ["demo", ""]
        self.post.side_effect = httpx.ReadTimeout(self.marker)
        self.assertFalse(auth.sign_in(self.config))
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.kwargs["timeout"], self.config.timeout)
        self.assertNotIn(self.marker, self.out.getvalue())

    def test_unexpected_success_body_cannot_grant_login(self):
        self.post.side_effect = [httpx.Response(200, json={"token": self.marker})]
        self.input.side_effect = ["demo", ""]
        self.assertFalse(auth.sign_in(self.config))
        self.assertNotIn(self.marker, self.out.getvalue())

    def test_hidden_input_unavailable(self):
        self.hidden.side_effect = auth.getpass.GetPassWarning()
        self.input.side_effect = ["demo"]
        self.assertFalse(auth.sign_in(self.config))
        self.post.assert_not_called()

    def test_bad_health_body_never_reaches_menu(self):
        request = httpx.Request("GET", self.config.api_url + "/health")
        for body in (self.marker, '{"status":"online","version":true}', 'null'):
            with self.subTest(length=len(body)):
                self.get.side_effect = [httpx.Response(200, request=request, text=body)]
                self.input.side_effect = ["0"]
                self.assertEqual(main.main(), 1)
        self.assertNotIn(self.marker, self.out.getvalue())
        self.assertNotIn("Новый анализ", self.out.getvalue())

    def test_health_version_cannot_insert_terminal_line(self):
        request = httpx.Request("GET", self.config.api_url + "/health")
        self.get.side_effect = [httpx.Response(200, request=request, json={
            "status": "online", "version": "0.1.0\nDEMO_LINE"
        })]
        self.input.side_effect = ["0"]
        main.main()
        self.assertNotIn("\nDEMO_LINE", self.out.getvalue())

    def test_health_version_boundaries(self):
        request = httpx.Request("GET", self.config.api_url + "/health")
        for value in ("0.0.0", "0.1.0", "12.34.56", ".".join(["9" * 10] * 3)):
            with self.subTest(value=value):
                self.get.side_effect = [httpx.Response(
                    200, request=request, json={"status": "online", "version": value}
                )]
                self.assertEqual(api.get_version(self.config), value)

    def test_health_version_rejects_ambiguous_values(self):
        request = httpx.Request("GET", self.config.api_url + "/health")
        for value in (None, False, 1, [], {}, "1.2", "01.2.3", "1.02.3", "1.2.03",
                      "1.2.3\n", "\t1.2.3", "1.2.3 ", "1.2.\u0663", "1.2.3\x1b[0m",
                      "1.2.3\u202e", "v1.2.3", "1.2.3-rc", "1.2." + "9" * 11):
            with self.subTest(value=value):
                self.get.side_effect = [httpx.Response(
                    200, request=request, json={"status": "online", "version": value}
                )]
                with self.assertRaises(ValueError):
                    api.get_version(self.config)
