"""Fixtures use invented inputs. No tests read the user's sessions."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins" / "context-insights" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from rollout import parse_rollout  # noqa: E402


def row(kind, **payload):
    return dict(type=kind, timestamp="2026-01-01T08:00:00.123+08:00", payload=payload)


def item(kind, **fields):
    return row("response_item", type=kind, **fields)


def event(kind, **fields):
    return row("event_msg", type=kind, **fields)


def count(tokens, cumulative=None):
    return event("token_count", info=dict(
        model_context_window=4096, last_token_usage=tokens,
        total_token_usage={"total_tokens": cumulative} if cumulative is not None else None))


def record(tokens, cumulative, response_id="r1"):
    return row("token_usage_record", usage=tokens, response_id=response_id, model="test-model",
               thread_id="one", thread_token_usage={"total_tokens": cumulative})


def message(role, text):
    return item("message", role=role, content=[dict(type="input_text", text=text)])


USAGE = dict(input_tokens=100, cached_input_tokens=82, output_tokens=15,
             reasoning_output_tokens=4, total_tokens=115)


class RolloutTests(unittest.TestCase):
    def parse(self, *lines):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "rollout.jsonl"
            path.write_bytes(b"\n".join(
                r if isinstance(r, bytes) else json.dumps(r).encode() for r in lines))
            result = parse_rollout(path)
            json.dumps(result, allow_nan=False)
            return result

    def test_usage_duplicates_and_equal_size_distinct_requests(self):
        d = self.parse(row("session_meta", id="one", cwd="/private/project"),
                       event("task_started", turn_id="1", model_context_window=4096),
                       row("turn_context", model="test-model", turn_id="1"),
                       record(USAGE, 115), record(USAGE, 115), count(USAGE, 115),
                       count(USAGE, 115), record(USAGE, 230, "r2"), count(USAGE, 230),
                       event("task_started", turn_id="2"), row("turn_context", turn_id="2", model="other"),
                       count(dict(input_tokens=123, output_tokens=4), 357))
        self.assertEqual(d["used"], 127)
        self.assertEqual(d["project"], "project")
        self.assertEqual(d["started"], 1767225600123)
        self.assertEqual(d["turns"], 2)
        self.assertEqual([s["turn"] for s in d["steps"]], [1, 1, 2])
        self.assertEqual(d["events"][0]["kind"], "model")
        self.assertEqual(d["steps"][0]["cached"], 82)
        self.assertEqual(d["steps"][1]["reasoning"], 4)
        self.assertEqual(d["steps"][1]["total"], 115)
        self.assertEqual(d["window"], 4096)

    def test_compaction_replaces_visible_history_and_marks_usage_stale(self):
        lines = [row("session_meta", id="one", base_instructions={"text": "base"}),
                 message("developer", "base"), message("user", "initial"),
                 item("custom_tool_call_output", output="output"),
                 record(USAGE, 115), count(USAGE, 115),
                 item("compaction", encrypted_content="not visible"),
                 row("compacted", replacement_history=[
                     message("developer", "base")["payload"], message("user", "短")["payload"],
                     item("compaction", encrypted_content="opaque")["payload"]])]
        d = self.parse(*lines)
        self.assertEqual(d["events"][0]["kind"], "compact")
        self.assertIsNone(d["used"])
        self.assertEqual(d["parts"]["system"], 1)
        self.assertEqual(d["parts"]["results"], 0)
        self.assertEqual(d["parts"]["user"], 1)
        self.assertGreater(d["steps"][0]["parts"]["results"], 0)
        d = self.parse(*lines, count(dict(total_tokens=12, input_tokens=0, output_tokens=0), 115))
        self.assertEqual(d["used"], 12)
        self.assertEqual(len(d["steps"]), 1)
        d = self.parse(*lines, record(USAGE, 500, "r2"), count(USAGE, 230), count(USAGE, 230))
        self.assertEqual(len(d["steps"]), 2)
        self.assertEqual(d["used"], 115)

    def test_child_keeps_inherited_context_only(self):
        d = self.parse(row("session_meta", id="one", parent_thread_id="parent", agent_nickname="reader",
                           subagent_history_start_ordinal=6),
                       row("session_meta", id="parent"), event("task_started", turn_id="old"),
                       message("user", "<skill><name>legacy</name></skill>"),
                       item("function_call", name="spawn_agent", call_id="old"), count(USAGE, 115),
                       event("task_started", turn_id="current"),
                       row("turn_context", turn_id="current", model="new"),
                       row("token_usage_record", thread_id="parent", usage=USAGE),
                       record(USAGE, 115))
        self.assertEqual((d["id"], d["parent"], d["agent"]), ("one", "parent", "reader"))
        self.assertEqual(d["turns"], 1)
        self.assertEqual(len(d["steps"]), 1)
        self.assertGreater(d["parts"]["skills"], 0)
        self.assertEqual((d["tools"], d["skills"]), ([], []))

    def test_command_details_and_private_text_are_not_returned(self):
        d = self.parse(message("user", "<environment_context>PRIVATE</environment_context>"),
                       message("user", "<skill>\n<name>reader</name>\nPRIVATE</skill>"),
                       item("additional_tools", tools=[dict(description="PRIVATE")]),
                       item("custom_tool_call", name="exec", call_id="1", input="PRIVATE"),
                       event("item_completed", item=dict(
                           type="CommandExecution", id="exec-123", command=["/bin/bash", "-lc",
                               "cat /PRIVATE/reader/SKILL.md"], exit_code=0,
                           duration=dict(secs=1, nanos=2_000_000), parsed_cmd=[
                               dict(type="read", path="/PRIVATE/reader/SKILL.md")])),
                       item("custom_tool_call_output", call_id="1", output=[{"text": "PRIVATE"}]),
                       item("function_call", name="apply_patch", call_id="2", arguments="PRIVATE"),
                       event("item_completed", item=dict(type="FileChange", id="2", status="failed",
                                                       changes={"/PRIVATE/main.py": {"content": "PRIVATE"}})),
                       item("function_call_output", call_id="2", output="PRIVATE"),
                       item("reasoning", encrypted_content="PRIVATE", summary=[dict(text="PRIVATE")]))
        self.assertNotIn("PRIVATE", json.dumps(d))
        self.assertEqual(len(d["tools"]), 2)
        self.assertEqual([s["name"] for s in d["skills"]], ["reader"])
        tool = d["tools"][0]
        self.assertEqual((tool["command"], tool["ms"], tool["action"]), ("cat", 1002, "读"))
        self.assertEqual(tool["file"], "SKILL.md")
        self.assertEqual(d["tools"][1]["file"], "main.py")
        self.assertEqual(d["tools"][1]["action"], "写")
        self.assertEqual(d["tools"][1]["status"], "failed")
        for key in ("results", "assistant", "tools", "injected", "skills"):
            self.assertGreater(d["parts"][key], 0)

    def test_malformed_partial_and_legacy_rows(self):
        d = self.parse(b"bad", b'{"type":"response_item"}', b"null", b"\xff",
                       item("function_call", name="exec_command", call_id="a",
                            arguments=json.dumps({"cmd": "/usr/bin/rg SECRET"})),
                       item("function_call_output", call_id="a", output="SECRET"),
                       event("token_count", info=None), count(USAGE), count(USAGE), b'{"type":')
        self.assertEqual(d["skipped"], 5)
        self.assertEqual(d["tools"][0]["command"], "rg")
        self.assertNotIn("SECRET", json.dumps(d))
        self.assertEqual(len(d["steps"]), 1)
        self.assertEqual(d["used"], 115)
        self.assertIsNone(self.parse()["used"])


if __name__ == "__main__":
    unittest.main()
