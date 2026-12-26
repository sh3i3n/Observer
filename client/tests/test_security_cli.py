"""Offline checks for terminal output and synthetic reports."""

import csv
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from rich.console import Console

from client import demo, export, history, menu, results
from client.demo import DemoRun, demo_results
from client.results import Link


class ConsoleSecurity(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        self.enterContext(redirect_stdout(self.out))
        self.enterContext(redirect_stderr(self.out))
        console = Console(file=self.out, force_terminal=False, color_system=None, width=100)
        for module in (demo, export, history, menu, results):
            self.enterContext(patch.object(module, "console", console))
        self.input = self.enterContext(patch.object(console, "input", side_effect=[]))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.folder = self.home / "Observer-Exports"
        self.row = demo_results()[0]

    def test_untrusted_choices_never_echo(self):
        marker = "fake-marker"
        values = [marker + chr(n) + "x" for n in (*range(32), 127, 155, 0x202e)]
        self.input.side_effect = [*values, "1", *values, "lab.invalid", "2",
                                  *values, "1", "e", *values, "0", "0", "0"]
        menu.run_menu()
        self.assertIn("lab.invalid -> log.invalid", self.out.getvalue())
        self.assertNotIn(marker, self.out.getvalue())
        self.assertFalse(self.folder.exists())

    def test_reports_exclude_environment_and_rejected_input(self):
        marker = "dummy-canary"
        self.input.side_effect = ["1", "lab.invalid/?token=" + marker, "lab.invalid",
                                  "e", "1", "e", "2", "e", "3", "0"]
        with patch.dict(os.environ, TEST_TOKEN=marker, TEST_PASSWORD=marker):
            menu.run_menu()
        self.assertNotIn(marker, self.out.getvalue())
        paths = list(self.folder.iterdir())
        self.assertEqual({p.suffix for p in paths}, {".json", ".html", ".csv"})
        for path in paths:
            self.assertNotIn(marker.encode(), path.read_bytes())

    def test_collision_preserves_existing_report(self):
        run = DemoRun(self.row.checked, (self.row,))
        first = export.save_report(run, "json", self.folder)
        original = first.read_bytes()
        candidate = first.stem.removeprefix("Observer-demo-")
        with patch.object(tempfile, "_get_candidate_names", return_value=iter([candidate, "next"])):
            second = export.save_report(DemoRun(self.row.checked, tuple(demo_results())),
                                        "json", self.folder)
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), original)
        self.assertNotEqual(second.read_bytes(), original)

    def test_invalid_format_cannot_select_path(self):
        run = DemoRun(self.row.checked, (self.row,))
        with self.assertRaises(ValueError):
            export.save_report(run, "../other.json", self.folder)
        self.assertFalse(list(self.home.iterdir()))

    def render_target(self, target, fmt):
        row = Link(self.row.source, target, self.row.checked)
        with patch.object(export, "demo_results", return_value=[row]):
            return export.render_report(DemoRun(row.checked, (row,)), fmt)

    def test_csv_embedded_delimiters_keep_one_record(self):
        target = 'https://demo.invalid/"\r\n=1+1,extra'
        rows = list(csv.reader(io.StringIO(self.render_target(target, "csv")), strict=True))
        self.assertEqual([len(row) for row in rows], [5, 5])
        self.assertEqual(rows[1][3], target)

    def test_csv_target_formula_after_whitespace(self):
        with self.assertRaises(ValueError):
            self.render_target("\r\n\t =1+1", "csv")

    def test_html_target_stays_inside_text_node(self):
        value = '</td><img alt="dummy">&'
        tags, data = [], []
        parser = HTMLParser()
        parser.handle_starttag = lambda tag, attrs: tags.append(tag)
        parser.handle_data = data.append
        parser.feed(self.render_target(value, "html"))
        parser.close()
        self.assertNotIn("img", tags)
        self.assertIn(value, data)
        self.assertEqual(tags.count("td"), 3)
