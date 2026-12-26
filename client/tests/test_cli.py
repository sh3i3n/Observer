import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rich.cells import cell_len
from rich.console import Console

from client import demo, results
from client.results import Link


class OutputTests(unittest.TestCase):
    def render(self, rows, width=80):
        stream = io.StringIO()
        console = Console(file=stream, width=width, force_terminal=False, color_system=None)
        with patch.object(results, "console", console):
            results.show_results(rows)
        text = stream.getvalue()
        self.assertTrue(all(cell_len(line) <= width for line in text.splitlines()))
        return text

    def test_normalization(self):
        self.assertEqual(demo.normalize_page(" HTTPS://LAB.INVALID/ "), "https://lab.invalid")
        self.assertEqual(demo.normalize_page("lab.invalid/A"), "https://lab.invalid/A")

    def test_bad_input(self):
        for value in ("", "x.invalid.org", "-x.invalid", "x..invalid", "x.invalid:80",
                      "user@x.invalid", "x.invalid?x", "http://x.invalid", "x.invalid/\x1b"):
            with self.subTest(value=value):
                self.assertIsNone(demo.normalize_page(value))

    def test_empty(self):
        out = self.render([])
        self.assertIn("ссылок нет", out)
        self.assertNotIn("->", out)

    def test_cycles_and_duplicates(self):
        a = demo.demo_results()[0]
        out = self.render([a, a, Link(a.target, a.source, a.checked), Link(a.target, a.target, a.checked)])
        self.assertIn("Число связей — 3", out)
        self.assertEqual(out.count("lab.invalid -> log.invalid"), 1)
        self.assertIn("log.invalid -> lab.invalid", out)
        self.assertIn("log.invalid -> log.invalid", out)

    def test_width_and_long_values(self):
        a = demo.demo_results()[0]
        row = Link(a.source + "/" + "X"*143, a.target + "/" + "Y"*124, a.checked)
        for width in (20, 36, 71, 72, 80, 120):
            with self.subTest(width=width):
                out = self.render([row], width)
                self.assertEqual(out.count("X"), 286)
                self.assertEqual(out.count("Y"), 248)
                self.assertIn("Источник", out)
                self.assertIn("Цель", out)
                self.assertIn("10.01.2026", out)
                self.assertEqual("Связь 1" in out, width < 72)

    def test_unsafe_rows(self):
        a = demo.demo_results()[0]
        for suffix in ("/\x1b[31mBAD", "/\nBAD", "/\rBAD", "/\u202eBAD"):
            with self.subTest(suffix=suffix):
                out = self.render([Link(a.source + suffix, a.target, a.checked), None])
                self.assertNotIn("BAD", out)
                self.assertNotIn("\x1b", out)
                self.assertNotIn("->", out)

    def test_literal_markup(self):
        a = demo.demo_results()[0]
        self.assertIn("[red]", self.render([Link(a.source + "/[red]", a.target, a.checked)], 60))


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / "Observer-Exports"

    def launch(self, keys):
        env = dict(os.environ, USERPROFILE=str(self.home), HOME=str(self.home),
                   COLUMNS="100", NO_COLOR="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        env.pop("FORCE_COLOR", None)
        proc = subprocess.run([sys.executable, "-B", "-m", "client.menu"],
                              cwd=Path(__file__).resolve().parents[2], env=env,
                              input=keys, capture_output=True, encoding="utf8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_cancel_is_not_saved(self):
        out = self.launch("1\n\n1\n0\n2\n0\n")
        self.assertEqual(out.count("Отменено"), 2)
        self.assertIn("История пуста", out)

    def test_history_selection_and_reset(self):
        out = self.launch("1\nbad\nlog.invalid\n1\nempty.invalid\n2\nx\n1\n2\n\n0\n")
        self.assertIn("Нужен домен", out)
        self.assertIn("Выбери номер", out)
        first, second = out.split("№1 •")[-1].split("№2 •")
        self.assertIn("ссылок нет", first)
        self.assertIn("lab.invalid -> log.invalid", second)
        self.assertIn("История пуста", self.launch("2\n0\n"))

    def test_empty_and_cancelled_export(self):
        out = self.launch("1\nempty.invalid\ne\n1\nlab.invalid\ne\n0\ne\n\n0\n")
        self.assertIn("Нет связей", out)
        self.assertFalse(self.folder.exists())

    def test_export_latest_and_selected(self):
        out = self.launch("1\nlog.invalid\n1\nart.invalid\ne\n9\n2\n2\n2\ne\n3\n0\n0\n")
        self.assertEqual(out.count("Сохранено"), 2)
        csv = next(self.folder.glob("*.csv"))
        html = next(self.folder.glob("*.html"))
        self.assertNotIn("lab.invalid", csv.read_text("utf-8-sig"))
        self.assertIn("lab.invalid", html.read_text("utf8"))

    def test_unwritable_destination(self):
        self.folder.write_bytes(b"keep")
        self.assertIn("Не удалось записать", self.launch("1\nlab.invalid\ne\n1\n0\n"))
        self.assertEqual(self.folder.read_bytes(), b"keep")
