"""Read one local Codex JSONL rollout. Return only aggregate data and safe labels."""
import json
import re
import shlex
from datetime import datetime, timezone
from pathlib import Path

PARTS = ("system", "tools", "user", "injected", "skills", "assistant", "results")
ACTIONS = {"read": "读", "search": "搜索", "list_files": "搜索"}
SENSITIVE = re.compile(r"(?i)(?:sk-[a-z0-9_-]{10,}|gh[pousr]_|github_pat_|AKIA[A-Z0-9]{16}|"
                       r"eyJ[\w-]{10,}\.|[a-z0-9]{40,}|(?:password|secret|token|api[-_]?key)[=:])")
SKILL = re.compile(r"^<skill>\s*<name>([^<>\r\n]{1,100})</name>", re.I)
SKILL_READ = re.compile(r"""(?:^|[;&|]\s*)(?:cat|sed|head|tail)\s+[^;&|\n]*?[/\\]([\w.:-]+)/SKILL\.md(?=$|[\s'";&|])""")
INJECTED = ("<environment_context>", "<permissions instructions>", "<user_instructions>",
            "# AGENTS.md", "<INSTRUCTIONS>", "<ide_context>", "<app-context>", "<skill>")
CALLS = ("function_call", "custom_tool_call", "local_shell_call")
OUTPUTS = ("function_call_output", "custom_tool_call_output", "local_shell_call_output")


def _num(value, default=0):
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and \
        0 <= value <= 2**53 - 1 else default


def _time(value):
    if isinstance(value, (float, int)):
        millis = _num(value if value >= 10**11 else value * 1000)
        return millis if millis < 253402214400000 else 0
    if not isinstance(value, str) or not value:
        return 0
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        millis = round(date.timestamp() * 1000)
        return millis if 0 < millis < 253402214400000 else 0
    except (ValueError, OverflowError, OSError):
        return 0


def _name(value):
    if isinstance(value, str) and re.fullmatch(r"[\w.:-]{1,100}", value) and not SENSITIVE.search(value):
        return value
    return ""


def _base(value):
    if not isinstance(value, str) or "://" in value:
        return ""
    name = value.replace("\\", "/").rstrip("/").split("/")[-1]
    if name not in (".", "..") and re.fullmatch(r"[\w.+()（） -]{1,120}", name) and not SENSITIVE.search(name):
        return name
    return ""


def _text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("text") if isinstance(value.get("text"), str) else ""
    if isinstance(value, list):
        return "\n".join(_text(c) for c in value if isinstance(c, (dict, str)))
    return ""


def _estimate(text):
    # Offline text heuristic. Count ASCII in groups of four and other characters singly.
    if not text:
        return 0
    ascii_count = len(text.encode("ascii", "ignore"))
    return len(text) - ascii_count + (ascii_count + 3) // 4


def _duration(item):
    duration = item.get("duration")
    if isinstance(duration, dict):
        return _num(duration.get("secs")) * 1000 + round(_num(duration.get("nanos")) / 1e6)
    return _num(item.get("duration_ms"), None)


def _command(argv):
    """Expose only the executable, never its arguments or the shell body."""
    try:
        if isinstance(argv, list):
            if len(argv) >= 3 and _base(argv[0]) in ("sh", "bash", "zsh", "fish") and \
                    isinstance(argv[1], str) and "c" in argv[1]:
                argv = argv[2]
            elif argv:
                return _name(_base(argv[0]))
        if isinstance(argv, str):
            words = shlex.shlex(argv[:4096], posix=True, punctuation_chars=True)
            words.whitespace_split = True
            for word in words:
                if re.match(r"^[A-Za-z_]\w*=", word) or word in ("env", "sudo", "command"):
                    continue
                return _name(_base(word))
    except ValueError:
        pass
    return ""


def _tool(ts, name):
    return dict(ts=ts, name=_name(name) or "tool", command="", status="pending",
                ms=None, file="", action="")


def _status(value):
    if value in ("completed", "success", "succeeded"):
        return "completed"
    if value in ("failed", "error", "declined", "aborted", "cancelled"):
        return "failed"
    return "unknown"


def _decode_args(args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except (ValueError, RecursionError):
            return {}
    return args if isinstance(args, dict) else {}


class _Rollout:
    def __init__(self):
        self.data = dict(id="", parent="", agent="", project="", model="", started=0, updated=0,
                         window=None, used=None, parts=dict.fromkeys(PARTS, 0), steps=[], events=[],
                         tools=[], skills=[], turns=0, skipped=0)
        self.meta = False
        self.base = ""
        self.start = 0
        self.turn_id = ""
        self.seen_responses = set()
        self.skill_turns = set()
        self.cumulative = None
        self.previous = None
        self.calls = {}
        self.ts = 0

    def metadata(self, p):
        self.meta = True
        source = p.get("source")
        sub = source.get("subagent") if isinstance(source, dict) else None
        spawn = sub.get("thread_spawn") if isinstance(sub, dict) else None
        spawn = spawn if isinstance(spawn, dict) else {}
        self.data.update(id=_name(p.get("id")),
                         review=p.get("thread_source") == "guardian_review",
                         parent=_name(p.get("parent_thread_id") or spawn.get("parent_thread_id")
                                      or p.get("forked_from_id")),
                         agent=_name(p.get("agent_nickname") or spawn.get("agent_nickname")
                                     or spawn.get("agent_role") or p.get("agent_role")),
                         project=_base(p.get("cwd")), started=_time(p.get("timestamp")) or self.ts)
        self.base = _text(p.get("base_instructions"))
        self.data["parts"]["system"] = _estimate(self.base)
        self.start = _num(p.get("subagent_history_start_ordinal"))

    def event(self, kind, label):
        self.data["events"].append(dict(ts=self.ts, kind=kind, label=label))

    def skill(self, value):
        name = _name(value)
        key = (self.data["turns"], name)
        if name and key not in self.skill_turns:
            self.data["skills"].append(dict(ts=self.ts, name=name))
            self.skill_turns.add(key)

    def model(self, value):
        name = _name(value)
        if name and name != self.data["model"]:
            if self.data["model"]:
                self.event("model", "切换模型 · " + name)
            self.data["model"] = name

    def turn(self, p, new=False):
        tid = p.get("turn_id")
        if (tid and tid != self.turn_id) or (not tid and (new or not self.data["turns"])):
            self.data["turns"] += 1
            self.turn_id = tid

    def context(self, p, active):
        kind, role = p.get("type"), p.get("role")
        parts = self.data["parts"]
        if kind in ("message", "agent_message"):
            text = _text(p.get("content"))
            if role in ("developer", "system"):
                if self.base and text == self.base:
                    return
                part = "system"
            elif role == "user":
                match = SKILL.match(text.lstrip())
                if match:
                    part = "skills"
                    if active:
                        self.skill(match.group(1).strip())
                else:
                    part = "injected" if text.lstrip().startswith(INJECTED) else "user"
            elif kind == "agent_message":
                part = "injected"
            else:
                part = "results" if role == "tool" else "assistant"
            parts[part] += _estimate(text)
        elif kind == "additional_tools":
            parts["tools"] += _estimate(json.dumps(p.get("tools") or [], ensure_ascii=False,
                                                   separators=(",", ":")))
        elif kind in CALLS:
            parts["assistant"] += _estimate(_text(p.get("input") or p.get("arguments")))
        elif kind in OUTPUTS:
            parts["results"] += _estimate(_text(p.get("output")))

    def compact(self, p, active):
        self.data["parts"] = dict.fromkeys(PARTS, 0)
        self.data["parts"]["system"] = _estimate(self.base)
        history = p.get("replacement_history")
        if isinstance(history, list) and history:
            for item in history:
                if isinstance(item, dict):
                    self.context(item, False)
        else:
            self.data["parts"]["injected"] += _estimate(_text(p.get("message")))
        if active:
            self.event("compact", "上下文压缩")
            self.data["used"] = None
            self.previous = None

    def usage(self, p, record):
        info = p if record else p.get("info")
        if not isinstance(info, dict):
            return
        d = self.data
        window = _num(info.get("model_context_window"))
        if window:
            d["window"] = window
        usage = info.get("usage" if record else "last_token_usage")
        if not isinstance(usage, dict):
            return
        if not any(_num(usage.get(k), None) is not None for k in ("total_tokens", "input_tokens", "output_tokens")):
            return
        inp, out = _num(usage.get("input_tokens")), _num(usage.get("output_tokens"))
        total = _num(usage.get("total_tokens"), inp + out)
        cached, reasoning = _num(usage.get("cached_input_tokens")), _num(usage.get("reasoning_output_tokens"))
        sig = (inp, cached, out, reasoning, total)
        cumulative = info.get("thread_token_usage" if record else "total_token_usage")
        amount = _num(cumulative.get("total_tokens"), None) if isinstance(cumulative, dict) else None
        response_id = info.get("response_id") if record and isinstance(info.get("response_id"), str) else ""
        if response_id and response_id in self.seen_responses:
            return
        if response_id:
            self.seen_responses.add(response_id)
        if not total and not inp and not out:
            return
        # Compaction can emit a window-size estimate without any model request.
        if not record and total and not inp and not out and ("input_tokens" in usage or "output_tokens" in usage):
            d["used"] = total
            return
        duplicate = amount is not None and amount == self.cumulative
        if self.previous and self.previous[0] == sig:
            prev_record, prev_amount = self.previous[1:]
            # After compaction the two counters can have different baselines.
            if prev_record and not record:
                duplicate = True
            elif prev_amount is None or amount is None:
                duplicate = not record
        if amount is not None:
            self.cumulative = amount
        self.previous = (sig, record, amount)
        if duplicate:
            if d["steps"] and window and not d["steps"][-1]["window"]:
                d["steps"][-1]["window"] = window
            return
        d["used"] = total
        if record:
            self.model(info.get("model"))
        if not d["turns"]:
            self.turn(info)
        d["steps"].append(dict(ts=self.ts, turn=d["turns"], model=d["model"], input=inp,
                               cached=cached, output=out, reasoning=reasoning, total=total,
                               window=d["window"], parts=d["parts"].copy()))

    def call(self, p):
        name = p.get("name") or p.get("type")
        entry = _tool(self.ts, name)
        if name in ("exec_command", "shell", "shell_command", "local_shell_call"):
            args = _decode_args(p.get("arguments") or p.get("action"))
            entry["command"] = _command(args.get("cmd") or args.get("command"))
        if name == "apply_patch" and isinstance(p.get("input"), str):
            match = re.search(r"^\*\*\* (?:Update|Add|Delete) File: (.+)$", p["input"], re.M)
            if match:
                entry.update(file=_base(match.group(1)), action="写")
        if name == "spawn_agent":
            self.event("agent", "启动子代理")
        self.data["tools"].append(entry)
        key = p.get("call_id") or p.get("id")
        if isinstance(key, str):
            self.calls[key] = entry

    def completed(self, item):
        kind = item.get("type")
        names = {"CommandExecution": "exec_command", "FileChange": "apply_patch",
                 "McpToolCall": item.get("tool"), "ImageView": "view_image"}
        if kind not in names:
            return
        key = item.get("id")
        found = self.calls.get(key) if isinstance(key, str) else None
        # functions.exec wraps zero or more real operations, each with its own ID.
        if found is None:
            found = next((t for t in reversed(self.calls.values())
                          if t["name"] in ("exec", names[kind]) and t["status"] == "pending"), None)
        if found is None:
            found = _tool(self.ts, names[kind])
            self.data["tools"].append(found)
        found.update(name=_name(names[kind]) or found["name"], status=_status(item.get("status")),
                     ms=_duration(item))
        if kind == "CommandExecution":
            command = item.get("command")
            found["command"] = _command(command)
            if isinstance(item.get("exit_code"), int):
                found["status"] = "failed" if item["exit_code"] else "completed"
            if found["status"] == "completed":
                shell = command[-1] if isinstance(command, list) and command else command
                if isinstance(shell, str) and "SKILL.md" in shell:
                    for skill in SKILL_READ.findall(shell[:8192]):
                        self.skill(skill)
            for cmd in item.get("parsed_cmd") or []:
                if isinstance(cmd, dict) and cmd.get("type") in ACTIONS:
                    path = cmd.get("path") or cmd.get("name")
                    found.update(action=ACTIONS[cmd["type"]], file=_base(path))
                    if found["status"] == "completed" and found["action"] == "读" and found["file"] == "SKILL.md":
                        self.skill(_base(str(Path(path).parent)))
                    break
        if kind == "FileChange" and isinstance(item.get("changes"), dict):
            found.update(action="写", file=_base(next(iter(item["changes"]), "")))
        if kind == "ImageView":
            found.update(action="读", file=_base(item.get("path")), status="completed")

    def accept(self, row, index):
        if not isinstance(row, dict) or not isinstance(row.get("payload"), dict) or not isinstance(row.get("type"), str):
            raise ValueError("invalid rollout record")
        p, top = row["payload"], row["type"]
        kind = p.get("type")
        if top in ("event_msg", "response_item") and not isinstance(kind, str):
            raise ValueError("missing item type")
        self.ts = _time(row.get("timestamp"))
        d = self.data
        if top == "session_meta" and not self.meta:
            self.metadata(p)
        active = index >= self.start
        if top == "response_item":
            self.context(p, active)
        elif top == "compacted":
            self.compact(p, active)
        if not active:
            return
        if not d["started"]:
            d["started"] = self.ts
        d["updated"] = max(self.ts, d["updated"])
        if top == "turn_context":
            self.turn(p)
            self.model(p.get("model"))
            if not d["project"]:
                d["project"] = _base(p.get("cwd"))
        elif top == "response_item":
            if kind in CALLS:
                self.call(p)
            elif kind in OUTPUTS and isinstance(p.get("call_id"), str):
                entry = self.calls.pop(p["call_id"], None)
                if entry:
                    entry["resultTokens"] = _estimate(_text(p.get("output")))
                    if entry["status"] == "pending":
                        entry["status"] = _status(p.get("status"))
        elif top == "token_usage_record":
            if not p.get("thread_id") or not d["id"] or p["thread_id"] == d["id"]:
                self.usage(p, True)
        elif top == "event_msg":
            if kind == "task_started":
                self.turn(p, new=True)
                d["window"] = _num(p.get("model_context_window")) or d["window"]
            elif kind == "token_count":
                self.usage(p, False)
            elif kind == "item_completed" and isinstance(p.get("item"), dict):
                self.completed(p["item"])


def parse_rollout(path):
    """Stream one rollout. Malformed or incomplete JSON lines are counted and skipped."""
    rollout = _Rollout()
    with Path(path).open("rb") as stream:
        for index, line in enumerate(stream):
            try:
                rollout.accept(json.loads(line), index)
            except (ValueError, TypeError, RecursionError, OverflowError):
                rollout.data["skipped"] += 1
    return rollout.data
