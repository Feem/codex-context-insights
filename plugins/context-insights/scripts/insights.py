"""Local Codex context dashboard. Does not need network access or third-party packages."""
import argparse
import datetime as dt
import gzip
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

from rollout import parse_rollout

ROOT = Path(__file__).resolve().parents[1]
UUID = r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"
ROLLOUT = re.compile(rf"rollout-.*?-({UUID})(?:_{UUID})?\.jsonl$")


def now_ms():
    return int(time.time() * 1000)


def titles(home, ids):
    """Only use explicit index labels. Never fall back to copying prompt text."""
    result = {}
    index = home / "session_index.jsonl"
    if not index.is_file() or index.is_symlink():
        return result
    with index.open("rb") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            name = record.get("thread_name")
            uid = record.get("id")
            if isinstance(uid, str) and uid in ids and isinstance(name, str):
                label = " ".join(name.split())[:96]
                result[uid] = re.sub(r"(?:sk-|ghp_|Bearer\s+)\S+|[\w-]{36,}", "…", label)
    return result


def inventory(home, only=None):
    """Resolve repeated rollout names before parsing. Avoid archived and linked files."""
    folder = home / "sessions"
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("找不到 Codex sessions 目录。请检查 CODEX_HOME 和本机日志权限。")
    found = {}
    for path in folder.rglob("rollout-*.jsonl"):
        match = ROLLOUT.fullmatch(path.name)
        if not match or (only and only != match[1]):
            continue
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
        except FileNotFoundError:
            continue
        key = (stat.st_mtime_ns, stat.st_size, path)
        if match[1] not in found or key > found[match[1]]:
            found[match[1]] = key
    return found


class Snapshot:
    """Keep just the derived metadata for unmodified files in RAM."""
    def __init__(self, home, current, demo=False, with_titles=True):
        self.home = home
        self.current = current
        self.demo = demo
        self.with_titles = with_titles
        self.files = None
        self.rows = {}
        self.data = None

    def read(self, only=None):
        if self.demo:
            if self.data is None:
                from demo import demo_sessions
                stamp = now_ms()
                rows = demo_sessions(stamp)
                self.data = dict(sessions=rows, current=rows[0]["id"], now=stamp,
                                 demo=True, unreadable=0)
            return self.data
        files = inventory(self.home, only)
        index = self.home / "session_index.jsonl"
        index_time = index.stat().st_mtime_ns if self.with_titles and index.exists() else 0
        signature = (files, index_time)
        if signature == self.files:
            return self.data
        names = titles(self.home, files) if self.with_titles else {}
        rows = {}
        for uid, key in files.items():
            if uid in self.rows and self.files[0].get(uid) == key:
                row = self.rows[uid]
            else:
                try:
                    row = parse_rollout(key[2])
                except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
                    continue
                if not row or row.get("id") != uid:
                    continue
            rows[uid] = dict(row, title=names.get(uid, ""))
        self.files = signature
        self.rows = rows
        self.data = dict(sessions=sorted(rows.values(), key=lambda r: r["updated"], reverse=True),
                         current=self.current if self.current in rows else "",
                         now=max(now_ms(), self.data["now"]+1 if self.data else 0),
                         demo=False, unreadable=len(files)-len(rows))
        return self.data


def summary(source, days, reviews=False):
    if not days and not source.current and not source.demo:
        raise ValueError("未识别当前线程。请在 Codex 对话中调用，或用 --thread 指定线程 ID。")
    data = source.read(None if days else source.current)
    sessions = data["sessions"]
    if days and not reviews:
        sessions = [r for r in sessions if not r.get("review")]
    if not days:
        row = next((r for r in sessions if r["id"] == data["current"]), None)
        if not row:
            raise ValueError("没有找到当前线程的可用日志。请检查会话是否已落盘。")
        sessions = [row]
    today = dt.date.today()
    cutoff = today - dt.timedelta(days=(days or 1) - 1)

    def included(item):
        return not days or cutoff <= dt.date.fromtimestamp(item["ts"] / 1000) <= today

    active = turns = calls = compactions = requests = 0
    totals = dict(input=0, cached=0, output=0, reasoning=0, total=0)
    for row in sessions:
        selected = [step for step in row["steps"] if included(step)]
        count = sum(included(t) for t in row["tools"])
        active += bool(selected or count or any(included(t) for t in row["skills"]) or
                       (not row["steps"] and included({"ts": row["updated"]})))
        turns += len({s["turn"] for s in selected if s["turn"]})
        calls += count
        compactions += sum(e["kind"] == "compact" and included(e) for e in row["events"])
        requests += len(selected)
        for step in selected:
            for key in totals:
                totals[key] += step[key]
    result = {"范围": f"近 {days} 天" if days else "当前会话", "活跃会话": active,
              "有请求的轮次": turns, "请求": requests, "累计Token": totals,
              "缓存命中率": f"{totals['cached']/totals['input']:.1%}" if totals["input"] else None,
              "工具调用": calls, "压缩": compactions, "未能解析的文件": data["unreadable"],
              "跳过的行": sum(r["skipped"] for r in sessions)}
    if not days:
        used, cap = row["used"], row["window"]
        result.update({"模型": row["model"], "最近上报占用": used, "窗口": cap,
                       "占用率": f"{used/cap:.1%}" if cap and used is not None else None,
                       "可见文本估算Token": row["parts"]})
        if len(row["steps"]) > 1:
            steps = row["steps"]
            peak = max(range(1, len(steps)), key=lambda i: steps[i]["total"]-steps[i-1]["total"])
            delta = steps[peak]["total"]-steps[peak-1]["total"]
            if delta > 0:
                result["单步最大增长"] = {"步骤": peak+1, "增加Token": delta}
    else:
        result["已排除系统审核线程数"] = len(data["sessions"])-len(sessions)
    if data["demo"]:
        result["演示数据"] = True
    return result


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def page(view, data=None):
    ui = ROOT / "ui"
    boot = encode({"view": view, "data": data}).replace("<", r"\u003c")
    return ((ui / "index.html").read_text(encoding="utf8")
            .replace("/*CSS*/", (ui / "style.css").read_text(encoding="utf8"))
            .replace("/*APP*/", (ui / "app.js").read_text(encoding="utf8"))
            .replace("/*BOOT*/", boot)).encode("utf8")


def report(source, args):
    html = page(args.view, source.read())
    if args.output:
        path = args.output.expanduser().resolve()
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    else:
        descriptor, filename = tempfile.mkstemp(prefix="codex-insights-", suffix=".html")
        path = Path(filename)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(html)
    print(path)


def make_server(source, view, port=0):
    prefix = "/" + secrets.token_urlsafe(24) + "/"
    html = page(view)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log the URL or thread metadata.

        def do_GET(self):
            server = self.server
            if (self.headers.get("Host") != server.authority or
                    self.headers.get("Origin", server.origin) != server.origin or
                    self.headers.get("Sec-Fetch-Site") == "cross-site"):
                return self.send_error(403)
            if self.path not in (prefix, prefix + "data"):
                return self.send_error(404)
            server.active = time.monotonic()
            compressed = False
            status = 200
            if self.path == prefix:
                body, mime = html, "text/html"
            else:
                mime = "application/json"
                try:
                    data = source.read()
                    if server.cached is not data:
                        body = encode(data).encode()
                        server.packed = gzip.compress(body, compresslevel=3)
                        server.cached = data
                    if self.headers.get("X-Insights-Version") == str(data["now"]):
                        body, status = b"", 204
                    elif "gzip" in self.headers.get("Accept-Encoding", ""):
                        body, compressed = server.packed, True
                    else:
                        body = encode(data).encode()
                except (OSError, ValueError):
                    body, status = b'{"error":"sessions"}', 503
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                             "connect-src 'self'; img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            if compressed:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

    class LocalServer(HTTPServer):
        # Do not let browser preconnect sockets block requests indefinitely.
        def get_request(self):
            conn, addr = super().get_request()
            conn.settimeout(2)
            return conn, addr

    server = LocalServer(("127.0.0.1", port), Handler)
    server.authority = "127.0.0.1:" + str(server.server_port)
    server.origin = "http://" + server.authority
    server.url = server.origin + prefix
    server.active = time.monotonic()
    server.cached = None
    server.timeout = 1
    return server


def run(args):
    if args.mode == "start":
        command = [sys.executable, "-B", str(Path(__file__).resolve()), "serve", *sys.argv[2:]]
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, start_new_session=True)
        line = child.stdout.readline().strip()
        if not line.startswith("http://127.0.0.1:"):
            raise ValueError(line or "无法启动本地面板，请尝试 report。")
        print(line)
        return
    source = Snapshot(args.home.expanduser(), args.thread, args.demo,
                      not args.no_titles and args.mode in ("serve", "start"))
    if args.mode == "summary":
        print(json.dumps(summary(source, args.days, args.include_reviews), ensure_ascii=False, indent=2))
    elif args.mode == "report":
        report(source, args)
    else:
        if not args.demo and not (source.home / "sessions").is_dir():
            raise ValueError("找不到 Codex sessions 目录。")
        with make_server(source, args.view, args.port) as server:
            print(server.url, flush=True)
            while time.monotonic() - server.active < args.idle:
                server.handle_request()


def main():
    cli = argparse.ArgumentParser(description="上下文洞察 · 本机只读 Codex 用量分析")
    cli.add_argument("mode", choices=["start", "serve", "summary", "report"],
                     help="后台面板、前台面板、终端摘要、离线快照")
    cli.add_argument("--home", type=Path, default=os.getenv("CODEX_HOME") or Path.home()/".codex")
    cli.add_argument("--thread", default=os.getenv("CODEX_THREAD_ID", ""))
    cli.add_argument("--view", choices=["overview", "session", "fleet"], default="overview")
    cli.add_argument("--days", type=int, help="summary 汇总最近 N 个自然日，默认只看本会话")
    cli.add_argument("--include-reviews", action="store_true", help="summary --days 包含系统审核线程")
    cli.add_argument("--output", type=Path, help="report 输出到一个新文件")
    cli.add_argument("--demo", action="store_true", help="只用合成数据")
    cli.add_argument("--no-titles", action="store_true", help="实时面板不读取会话标题")
    cli.add_argument("--port", type=int, default=0, help="指定本机端口，默认自动分配")
    cli.add_argument("--idle", type=int, default=900, help="自动退出前允许的空闲秒数")
    args = cli.parse_args()
    if args.days is not None and not 1 <= args.days <= 36500:
        cli.error("--days 应在 1 到 36500 之间")
    if args.idle < 1 or not 0 <= args.port <= 65535:
        cli.error("端口或空闲时长无效")
    try:
        run(args)
    except (OSError, ValueError) as exc:
        cli.exit(1, f"上下文洞察 · {exc}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
