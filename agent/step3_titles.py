import sys
import json
import random
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

_TEMPLATES_PATH = Path(__file__).parent.parent / "config" / "templates.json"


def _load_template_pool() -> dict:
    with open(_TEMPLATES_PATH, encoding="utf-8") as f:
        data = json.load(f)
    # 过滤掉注释键
    return {k: v for k, v in data.items() if not k.startswith("_")}

STYLE_META = {
    "informational": {
        "label": "信息型",
        "goal": "信息密度高，让用户觉得点进去有收获",
    },
    "emotional": {
        "label": "情绪型",
        "goal": "引发情绪共鸣或好奇，降低决策门槛",
    },
    "result": {
        "label": "结果型",
        "goal": "强调具体结果，让用户感受到可复制的价值",
    },
}

# 模板从 config/templates.json 加载，运行时惰性加载（避免 import 开销）
_TEMPLATE_POOL_CACHE: dict | None = None


def _get_template_pool() -> dict:
    global _TEMPLATE_POOL_CACHE
    if _TEMPLATE_POOL_CACHE is None:
        _TEMPLATE_POOL_CACHE = _load_template_pool()
    return _TEMPLATE_POOL_CACHE

# 话题关键词提取 + 填充变量
FILL_DEFAULTS = {
    "n": lambda topic: random.choice(["3", "5", "7"]),
    "task": lambda topic: _infer_task(topic),
    "time": lambda topic: random.choice(["30分钟", "1小时", "半天"]),
    "metric": lambda topic: _infer_metric(topic),
    "num": lambda topic: _extract_number(topic),
    "hook": lambda topic: _infer_hook(topic),
    "topic": lambda topic: _short_topic(topic),
}


TOPIC_TYPE_SIGNALS = {
    "tool":   ["工具", "软件", "App", "平台", "功能", "系统", "ChatGPT", "Sora", "Gemini", "Claude"],
    "method": ["方法", "公式", "策略", "教程", "技巧", "拆解", "冷启动", "SOP", "流程"],
    "review": ["测评", "对比", "实测", "横评", "评测"],
    # story 信号优先级最高：描述的是一个现象/案例，不是可操作的工具或方法
    "story":  ["月入", "涨粉", "爆火", "做到", "他是怎么", "他们", "为什么那么多", "一天做了"],
}

# 检测顺序：特异性从高到低，story/review 先于 tool
_TYPE_CHECK_ORDER = ["story", "review", "method", "tool"]


def _detect_topic_type(topic: str) -> str:
    for t in _TYPE_CHECK_ORDER:
        if any(s in topic for s in TOPIC_TYPE_SIGNALS[t]):
            return t
    return "tool"


# 语义约束：这些模板动词需要"可操作主语"（工具/方法），不能套在 story 类话题上
_TOOL_ACTION_MARKERS = ["用了{subject}以后", "靠{subject}", "用{subject}之后",
                        "我用{subject}", "用了{topic}以后", "用{topic}之后"]


def _is_semantically_valid(template: str, topic_type: str) -> bool:
    if topic_type in ("tool", "method", "review"):
        return True
    # story 类：过滤掉需要把话题当工具用的模板
    return not any(marker.split("{")[0] in template for marker in _TOOL_ACTION_MARKERS)


def _extract_subject(topic: str) -> str:
    """取话题中最核心的主语，去掉动词化后缀和结果描述。"""
    # 疑问句（X？Y）：主语在问号后面的 Y 部分，去掉结果性定语
    if "？" in topic:
        parts = topic.split("？", 1)
        after = parts[1].strip()
        # 去掉 "这几个/那几款" 这类指示词开头，只保留名词核心
        for prefix in ["这几个", "那几个", "这几款", "那几款", "这些", "那些"]:
            if after.startswith(prefix):
                after = after[len(prefix):]
        # 截到第一个形容词性结尾（真的/好的/最/很）前
        for adj_end in ["真的好用", "好用", "最好", "很好", "不错"]:
            if adj_end in after:
                after = after.split(adj_end)[0].strip()
        base = after.strip() if len(after.strip()) >= 4 else parts[0].strip()
    elif "：" in topic:
        base = topic.split("：")[0].strip()
    elif "，" in topic:
        base = topic.split("，")[0].strip()
    else:
        base = topic

    for suffix in ["测评", "实测", "拆解", "对比", "教程", "发布", "上线", "更新",
                    "正式开放", "开放", "公测", "内测"]:
        if base.endswith(suffix) and len(base) > len(suffix):
            base = base[: -len(suffix)].strip()
    return base[:12] if len(base) > 12 else base


def _short_topic(topic: str) -> str:
    """话题短描述，用于方法类模板的 {topic} 占位。"""
    base = topic.split("：")[0].strip() if "：" in topic else topic
    base = base.split("，")[0].strip() if "，" in base else base
    return base[:14] if len(base) > 14 else base


def _story_achievement(topic: str) -> str:
    """
    从 story 类话题中提取核心成就/数字，作为 {topic} 占位。
    e.g. "月均涨粉10万的AI号，内容策略全拆解" → "月均涨粉10万"
         "抖音AI创作者月入10万，他是怎么做到的" → "月入10万"
    """
    import re
    # 优先抓"动词+数字+单位"结构（最能表达成就感）
    m = re.search(r"((?:月入|涨粉|粉丝|播放|变现|月赚)\d+(?:万|K|w|W|千)?(?:粉|块|元)?)", topic)
    if m:
        return m.group(1)
    # 次选：数字+单位（3倍/5000粉/10万）
    m = re.search(r"\d+(?:万|K|倍|粉|条|个)", topic)
    if m:
        return m.group(0)
    # 兜底：取第一个动词短语之前的部分
    return _short_topic(topic)


def _extract_number(topic: str) -> str:
    """从话题中提取有意义的数字（只带规模单位，不带时间单位）。"""
    import re
    # 优先提取带规模单位的数字（万/K/倍/%/个/条），不抓时间单位避免"30天次"
    m = re.search(r"(\d+(?:\.\d+)?(?:万|K|倍|%|个|条))", topic)
    if m:
        return m.group(1)
    m = re.search(r"\d{4,}", topic)  # 4位以上纯数字（如5000）
    if m:
        return m.group(0)
    return random.choice(["3", "5", "10"])


def _infer_task(topic: str) -> str:
    if "视频" in topic or "剪辑" in topic:
        return "视频制作"
    if "脚本" in topic or "写" in topic:
        return "内容创作"
    if "运营" in topic or "涨粉" in topic:
        return "账号运营"
    return "日常工作"


def _infer_metric(topic: str) -> str:
    if "涨粉" in topic or "粉丝" in topic:
        return "粉丝增长"
    if "播放" in topic or "点击" in topic:
        return "播放量"
    if "效率" in topic or "时间" in topic:
        return "工作效率"
    return "内容产出量"


def _infer_hook(topic: str) -> str:
    if "测评" in topic or "对比" in topic:
        return "真实数据说话"
    if "教程" in topic or "方法" in topic:
        return "步骤清晰可复用"
    if "爆款" in topic or "涨粉" in topic:
        return "可直接套用的方法"
    return "结论比你想的有用"


def _render_template(template: str, topic: str, topic_type: str = "tool") -> str:
    subject = _extract_subject(topic)
    filled = template.replace("{subject}", subject)

    # story 类用成就描述替换 {topic}，其他类型用短标题
    topic_fill = _story_achievement(topic) if topic_type == "story" else _short_topic(topic)
    filled = filled.replace("{topic}", topic_fill)

    for key, fn in FILL_DEFAULTS.items():
        if f"{{{key}}}" in filled and key != "topic":  # topic 已处理
            filled = filled.replace(f"{{{key}}}", fn(topic))
    return filled


def generate_titles(
    topic: str,
    style_preference: str | None = None,
    used_templates: set | None = None,
) -> list[dict]:
    """
    style_preference: "情绪优先" | "信息优先" | "结果优先" | None（全部生成）
    used_templates:   跨话题共享，避免同批结果中同一模板重复出现
    """
    if used_templates is None:
        used_templates = set()

    topic_type = _detect_topic_type(topic)
    pool = _get_template_pool()
    results = []

    for style, type_templates in pool.items():
        candidates = type_templates.get(topic_type, type_templates["tool"])

        # 语义约束：过滤掉不适合该话题类型的模板
        valid = [t for t in candidates if _is_semantically_valid(t, topic_type)]
        if not valid:
            valid = candidates  # 无可用模板时降级，不崩溃

        # 多样性约束：优先选没用过的模板，全用过才复用
        fresh = [t for t in valid if t not in used_templates]
        template = random.choice(fresh if fresh else valid)
        used_templates.add(template)

        text = _render_template(template, topic, topic_type=topic_type)
        results.append({
            "text": text,
            "style": style,
            "style_label": STYLE_META[style]["label"],
            "style_goal": STYLE_META[style]["goal"],
        })
    return results


def generate_titles_for_topics(topics: list[dict]) -> list[dict]:
    output = []
    for item in topics:
        output.append({
            "topic": item["topic"],
            "titles": generate_titles(item["topic"]),
        })
    return output


if __name__ == "__main__":
    test_topics = [
        {"topic": "ChatGPT新功能发布：可以直接生成视频了"},
        {"topic": "AI自动剪辑软件测评：真的能替代剪映吗"},
        {"topic": "个人IP冷启动：0粉账号30天涨粉5000的方法"},
    ]

    results = generate_titles_for_topics(test_topics)
    for item in results:
        print(f"\n选题：{item['topic']}")
        print("─" * 50)
        for t in item["titles"]:
            print(f"  [{t['style_label']}] {t['text']}")
            print(f"    → 设计目标：{t['style_goal']}")
