"""Dashboard integration tests. All logs, indexes and reports are temporary fixtures."""
import datetime as dt
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins" / "context-insights" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import insights  # noqa: E402

A, B, C = [f"12345678-1234-1234-1234-{n:012d}" for n in range(3)]


def row(kind, day=15, **payload):
    stamp = dt.datetime(2026, 12, day, 12).astimezone().isoformat()
    return dict(type=kind, timestamp=stamp, payload=payload)


def usage(day=15, inp=100):
    return row("token_usage_record", day, model="demo-model", model_context_window=1000,
               usage=dict(input_tokens=inp, cached_input_tokens=50,
                          output_tokens=20, reasoning_output_tokens=4, total_tokens=inp+20))


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.logs = self.home / "sessions" / "2026" / "12" / "15"
        self.logs.mkdir(parents=True)
        self.index = self.home / "session_index.jsonl"
        self.source = insights.Snapshot(self.home, A)

    def log(self, uid, *items, suffix="", meta=None):
        path = self.logs / f"rollout-2026-12-15T12-00-00-{uid}{suffix}.jsonl"
        records = [row("session_meta", 13, id=meta or uid), *items]
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        return path

    def cli(self, *args, thread=A):
        env = dict(os.environ, CODEX_HOME=str(self.home), CODEX_THREAD_ID=thread)
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / "insights.py"), *args],
                              env=env, capture_output=True, text=True, timeout=10)

    def test_cli_current_only_is_read_only(self):
        self.log(A, usage(14), usage(15, 300))
        self.log(B, usage(15, 600))
        self.index.write_text(json.dumps(dict(id=A, thread_name="private-title")))

        def files():
            return {p: (p.stat().st_mtime_ns, p.read_bytes())
                    for p in self.home.rglob("*") if p.is_file()}

        before = files()
        run = self.cli("summary")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("private-title", run.stdout)
        result = json.loads(run.stdout)
        self.assertEqual(result["请求"], 2)
        self.assertEqual(result["累计Token"]["total"], 440)
        self.assertEqual(result["缓存命中率"], "25.0%")
        self.assertEqual(result["最近上报占用"], 320)
        self.assertEqual(result["占用率"], "32.0%")
        for missing in ("", C):
            self.assertNotEqual(self.cli("summary", thread=missing).returncode, 0)
        self.assertNotEqual(self.cli("summary", "--days", "0").returncode, 0)
        self.assertEqual(before, files())

    def test_calendar_cutoff_applies_to_each_request_tool_and_compaction(self):
        class Today(dt.date):
            @classmethod
            def today(cls):
                return cls(2026, 12, 15)

        self.log(A, usage(13), row("response_item", 13, type="function_call", name="old"),
                 row("compacted", 13), usage(14, 200), row("compacted", 15),
                 row("response_item", 15, type="function_call", name="new"), usage(15, 300))
        self.log(B, usage(14), usage(16, 700))
        with patch.object(insights.dt, "date", Today):
            today = insights.summary(self.source, 1)
            both = insights.summary(self.source, 2)
        self.assertEqual((today["活跃会话"], today["请求"], today["累计Token"]["total"]), (1, 1, 320))
        self.assertEqual((both["活跃会话"], both["请求"], both["工具调用"], both["压缩"]), (2, 3, 1, 1))
        self.assertEqual(both["累计Token"], dict(input=600, output=60, reasoning=12, cached=150, total=660))

    def test_latest_rollout_per_id_excludes_links_and_mismatched_ids(self):
        old = self.log(A, usage())
        new = self.log(A, usage(15, 240), suffix="_" + B)
        os.utime(old, (1, 1))
        self.log(B, usage(), meta=C)
        (self.logs / f"rollout-link-{C}.jsonl").symlink_to(new)
        self.assertEqual(set(insights.inventory(self.home)), {A, B})
        data = self.source.read()
        self.assertEqual(data["unreadable"], 1)
        self.assertEqual([(r["id"], r["used"]) for r in data["sessions"]], [(A, 260)])

    def test_reviews_are_optional_and_out_of_range_dates_are_skipped(self):
        now = dt.datetime.now().astimezone().isoformat()
        self.log(A, dict(usage(), timestamp=now), dict(usage(), timestamp=2**53-1))
        path = self.log(B, dict(usage(), timestamp=now))
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[0]["payload"].update(parent_thread_id=A, thread_source="guardian_review")
        path.write_text("".join(json.dumps(r)+"\n" for r in rows))
        self.assertEqual(insights.summary(self.source, 1)["请求"], 1)
        self.assertEqual(insights.summary(self.source, 1, reviews=True)["请求"], 2)

    def test_cache_refresh_reparses_only_changed_logs_and_recovers_partial_line(self):
        path = self.log(A, usage())
        self.log(B, usage(14))
        with patch.object(insights, "parse_rollout", wraps=insights.parse_rollout) as parse:
            first = self.source.read()
            self.assertIs(first, self.source.read())
            self.assertEqual(parse.call_count, 2)
            final = json.dumps(usage(15, 350))
            with path.open("a") as log:
                log.write("bad-json\n" + final[:10])
            partial = next(r for r in self.source.read()["sessions"] if r["id"] == A)
            self.assertEqual((partial["skipped"], partial["used"]), (2, 120))
            with path.open("a") as log:
                log.write(final[10:] + "\n")
            recovered = next(r for r in self.source.read()["sessions"] if r["id"] == A)
            self.assertEqual((recovered["skipped"], recovered["used"]), (1, 370))
            self.assertEqual(parse.call_count, 4)
            self.assertEqual(next(r for r in first["sessions"] if r["id"] == A)["skipped"], 0)

    def test_titles_are_opt_in_for_exports_and_scoped_to_each_thread(self):
        self.log(A, row("response_item", type="message", role="user", content="private-prompt"))
        self.log(B, usage())
        self.index.write_text("bad\n" + json.dumps(dict(id=A, thread_name="first")) + "\n")
        self.assertEqual(self.source.read(A)["sessions"][0]["title"], "first")
        with self.index.open("a") as index:
            index.write(json.dumps(dict(id=A, thread_name="latest\nsk-fake-key")) + "\n")
            index.write(json.dumps(dict(id=C, thread_name="unrelated")) + "\n")
        os.utime(self.index, (1, 1))
        self.assertEqual(self.source.read(A)["sessions"][0]["title"], "latest …")
        data = self.source.read()
        self.assertEqual({r["id"]: r["title"] for r in data["sessions"]}, {A: "latest …", B: ""})
        with patch.object(insights, "titles", side_effect=AssertionError("read private labels")):
            hidden = insights.Snapshot(self.home, A, with_titles=False).read()
        self.assertTrue(all(r["title"] == "" for r in hidden["sessions"]))
        self.assertNotIn("private-prompt", insights.encode(data))

    def test_offline_report_escapes_data_and_never_overwrites(self):
        self.log(A, usage())
        label = "</script><script>alert(1)</script>"
        self.index.write_text(json.dumps(dict(id=A, thread_name=label)))
        ui = self.home / "ui"
        ui.mkdir()
        (ui / "index.html").write_text("<script>/*BOOT*/</script>")
        (ui / "style.css").touch()
        (ui / "app.js").touch()
        output = self.home / "report.html"
        args = SimpleNamespace(view="session", output=output)
        with patch.object(insights, "ROOT", self.home), redirect_stdout(io.StringIO()):
            insights.report(self.source, args)
            html = output.read_text()
            self.assertEqual(html.count("</script>"), 1)
            data = json.loads(html.removeprefix("<script>").removesuffix("</script>"))
            self.assertEqual(data["data"]["sessions"][0]["title"], label)
            if os.name == "posix":
                self.assertEqual(output.stat().st_mode & 0o077, 0)
            with self.assertRaises(FileExistsError):
                insights.report(self.source, args)
            self.assertEqual(output.read_text(), html)
            with patch.object(insights, "titles", side_effect=AssertionError("read private labels")):
                args.output = self.home / "default.html"
                args.mode, args.thread, args.home, args.demo, args.no_titles = "report", A, self.home, False, False
                insights.run(args)
                self.assertNotIn("alert(1)", args.output.read_text())


if __name__ == "__main__":
    unittest.main()
