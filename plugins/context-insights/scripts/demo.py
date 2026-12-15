"""Synthetic Codex activity for offline demos. All timestamps are Unix milliseconds."""

from datetime import datetime, timedelta
from random import Random
from uuid import UUID


TOPICS = {
    "storefront": [
        "优化商品搜索的召回策略", "修复筛选条件丢失", "对齐购物车优惠金额", "重构订单详情页",
        "增加库存预警", "完善空搜索结果页", "拆分推荐卡片组件", "排查结算接口超时",
        "补齐退款流程测试", "优化首页首屏加载", "接入地址自动补全", "支持批量导入商品",
    ],
    "data-studio": [
        "核对渠道订单口径", "绘制留存曲线", "增加报表导出进度", "修正周报时区",
        "分析搜索漏斗", "压缩历史快照", "检查埋点重复上报", "构建指标字典",
        "优化大表分页", "实现维度联动筛选", "增加同比趋势图", "核对数据延迟",
    ],
    "service-kit": [
        "合并重复缓存请求", "完善发布检查清单", "修复断线重试", "补齐接口契约测试",
        "排查连接池耗尽", "增加请求耗时统计", "清理过期配置", "测试并发任务取消",
        "调整队列消费顺序", "生成接口示例", "拆分集成测试", "重构错误处理",
    ],
}

TOOLS = (
    ("exec_command", "rg", "搜索"), ("exec_command", "sed", "读"),
    ("exec_command", "git", ""), ("apply_patch", "", "写"),
    ("exec_command", "pytest", ""), ("update_plan", "", ""),
)
FILES = ("search.py", "test_search.py", "schema.py", "ranking.py", "settings.toml", "README.md")
MODELS = ("gpt-5.4", "gpt-5.4-mini", "gpt-5.5")


def demo_sessions(now: int) -> list[dict]:
    rng = Random(125)
    window = 258_400

    def session(project, title, end, count, *, parent="", agent="", current=False):
        model = MODELS[0] if current else rng.choice(MODELS)
        start = end - (count - 1) * 45_000
        steps, events, tools, skills = [], [], [], []
        parts = dict(system=4100, tools=7200, user=0, injected=1800, skills=0, assistant=0, results=0)
        turn = 0
        for index in range(count):
            ts = start + index * 45_000
            if current and index == 12:
                model = MODELS[-1]
                events.append(dict(ts=ts, kind="model", label=f"切换至 {model}"))
            if current and index == 23:
                parts.update(user=210, injected=5300, skills=0, assistant=0, results=0)
                events.append(dict(ts=ts, kind="compact", label="压缩历史消息"))
            if index % 5 == 0:
                turn += 1
                parts["user"] += rng.randint(100, 590)
            if index in (1, 15, 25):
                skills.append(dict(ts=ts, name=rng.choice(("tdd", "code-review", "diagnosing-bugs"))))
                parts["skills"] += rng.randint(1000, 3500)
            if index:
                result = rng.randint(1700, 14_500 if current else 8500)
                parts["results"] += result
                tools[-1]["resultTokens"] = result
            input_tokens = sum(parts.values()) + rng.randint(100, 900)
            cached = int(min(steps[-1]["input"], input_tokens) * rng.uniform(.74, .99)) if index else 0
            output = rng.randint(350, 2500)
            reasoning = int(output * rng.uniform(.25, .78))
            parts["assistant"] += output - reasoning
            steps.append(dict(ts=ts, turn=turn, model=model, input=input_tokens, cached=cached,
                              output=output, reasoning=reasoning, total=input_tokens + output,
                              window=window, parts=parts.copy()))
            name, command, action = rng.choice(TOOLS)
            tools.append(dict(ts=ts, name=name, command=command, action=action,
                              file=rng.choice(FILES) if action else "", ms=rng.randint(35, 7200),
                              status="failed" if rng.random() < .065 else "completed"))
        return dict(id=str(UUID(int=rng.getrandbits(128), version=4)), title=title,
                    parent=parent, agent=agent, project=project, model=model, started=start,
                    updated=end, window=window, used=steps[-1]["total"], parts=parts,
                    steps=steps, events=events, tools=tools, skills=skills, turns=turn, skipped=0)

    topics = [(project, title) for project, titles in TOPICS.items() for title in titles]
    main = session(*topics.pop(0), now, 35, current=True)
    sessions = [main]
    for index, name, title in [(3, "Ada", "检查分词规则"), (5, "Lin", "评估召回覆盖率"),
                               (17, "Kai", "补齐搜索回归测试")]:
        start = main["steps"][index]["ts"]
        child = session(main["project"], title, start + 270_000, 7, parent=main["id"], agent=name)
        sessions.append(child)
        main["events"].append(dict(ts=start, kind="agent", label=f"派发给 {name} · {title}"))
    main["events"].sort(key=lambda item: item["ts"])

    # Leave gaps in earlier weeks. Anchor previous days in local time, even near midnight.
    today = datetime.fromtimestamp(now / 1000)
    days = list(range(1, 7))
    for week in range(1, 8):
        days.extend(rng.sample(range(week * 7, week * 7 + 7), 4))
    rng.shuffle(topics)
    for day in days:
        end = (today - timedelta(days=day)).replace(hour=rng.randint(10, 21), minute=rng.randrange(60))
        count = rng.randint(17, 29) if day < 7 else rng.randint(4, 16)
        sessions.append(session(*topics.pop(), int(end.timestamp() * 1000), count))
    return sorted(sessions, key=lambda item: item["updated"], reverse=True)
