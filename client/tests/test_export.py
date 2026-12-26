import csv
import io
import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from client import export
from client.demo import DemoRun, demo_results
from client.results import Link


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.links = tuple(demo_results())
        self.run_data = DemoRun(self.links[0].checked, self.links)

    def save(self, fmt):
        return export.save_report(self.run_data, fmt, self.directory)

    def test_json(self):
        data = json.loads(self.save("json").read_text("utf8"))
        self.assertIs(data["synthetic"], True)
        self.assertEqual(data["finished_utc"], self.run_data.finished.isoformat())
        self.assertEqual([row["target"] for row in data["links"]], [r.target for r in self.links])

    def test_csv(self):
        with self.save("csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row["source"] for row in rows], [r.source for r in self.links])
        self.assertTrue(all(row["dataset"] == "SYNTHETIC" for row in rows))

    def test_html(self):
        tags = []
        parser = HTMLParser()
        parser.handle_starttag = lambda tag, attrs: tags.append(tag)
        text = self.save("html").read_text("utf8")
        parser.feed(text)
        self.assertEqual(tags.count("td"), 3 * len(self.links))
        self.assertIn("Синтетические данные", text)
        self.assertNotIn("script", tags)

    def test_unique_files(self):
        first = self.save("json")
        first.write_bytes(b"keep")
        second = self.save("json")
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), b"keep")
        self.assertTrue(second.is_file())

    def test_reject_non_fixture(self):
        row = Link("https://else.invalid/?token=dummy", "https://lab.invalid", self.run_data.finished)
        for fmt in export.FORMATS.values():
            with self.subTest(fmt=fmt), self.assertRaises(ValueError):
                export.save_report(DemoRun(row.checked, (row,)), fmt, self.directory)
        self.assertFalse(list(self.directory.iterdir()))

    def render_fixture(self, value, fmt):
        # Exercise encoding independently of the built-in fixture allowlist.
        row = Link(value, self.links[0].target, self.run_data.finished)
        with patch.object(export, "demo_results", return_value=[row]):
            return export.render_report(DemoRun(row.checked, (row,)), fmt)

    def test_formula_prefixes(self):
        for prefix in "=+-@":
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                self.render_fixture(" \t" + prefix + "1", "csv")

    def test_csv_quoting(self):
        value = 'a,"b"\nline'
        rows = list(csv.reader(io.StringIO(self.render_fixture(value, "csv"))))
        self.assertEqual(rows[1][2], value)

    def test_html_escape(self):
        text = self.render_fixture('<script>"&</script>', "html")
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;script&gt;&quot;&amp;&lt;/script&gt;", text)

    def test_write_failure_removes_partial_file(self):
        def failing_file(**kwargs):
            stream = tempfile.NamedTemporaryFile(**kwargs)
            stream.write = unittest.mock.Mock(side_effect=OSError("simulated"))
            return stream

        with patch.object(export, "NamedTemporaryFile", failing_file), self.assertRaises(OSError):
            self.save("html")
        self.assertFalse(list(self.directory.iterdir()))
