import sys
import re
import json
from dataclasses import dataclass, field
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

_SCORING_PATH = Path(__file__).parent.parent / "config" / "scoring.json"
_scoring_config_cache: dict | None = None


def _load_scoring_config(platform: str = "default") -> dict:
    global _scoring_config_cache
    if _scoring_config_cache is None:
        with open(_SCORING_PATH, encoding="utf-8") as f:
            _scoring_config_cache = json.load(f)
    cfg = _scoring_config_cache
    if platform == "default" or platform not in cfg.get("platforms", {}):
        return cfg["default"]
    return cfg["platforms"][platform]

# ── 信号字典 ──────────────────────────────────────────────────────────────────

EMOTION_SIGNALS = {
    "强情绪词": ["离谱", "震惊", "慌", "疯了", "绝了", "太强了", "太可怕", "上头", "破防"],
    "第一人称强化": ["我再也", "我真的", "我测了", "我做了", "我用了"],
    "转折否定": ["再也不", "从来没", "没想到", "完全没"],
    "感叹括号": [r"\（[^）]{2,8}）", r"\([^\)]{2,8}\)"],  # regex patterns
}

INFORMATION_SIGNALS = {
    "数字+单位": [r"\d+(?:个|倍|条|万|分钟|小时|天|步|款|%|次)"],
    "数字裸词": [r"\d{3,}"],
    "具体工具名": ["ChatGPT", "Sora", "Gemini", "Claude", "剪映", "Midjourney", "Cursor", "Notion"],
    "结构词": ["完整", "全流程", "全说清楚", "深度", "横评", "拆解", "对比"],
}

CLICK_SIGNALS = {
    "结果缺口": ["结论让我意外", "结果是这样", "结果有点", "最后发现", "才发现"],
    "对比悬念": ["vs", "真的能", "到底", "究竟", "能不能", "有没有"],
    "结果导向": [r"做到了\S+", r"涨了\S+", r"压缩到", r"省掉了", r"做了\d+"],
    "排名/选择": ["最终答案", "我真实选择", "这是我", "排名"],
    "反直觉": ["没想到", "出乎意料", "比你想", "大多数人"],
}

PENALTY_RULES = [
    (lambda t: len(t) < 10, -0.25, "标题过短（<10字）"),
    (lambda t: len(t) > 30, -0.1,  "标题过长（>30字）"),
    (lambda t: t.count("的") > 3,  -0.15, "助词'的'密度过高，读感弱"),
    (lambda t: not any(c in t for c in "？！（）：…"), -0.05, "缺少标点节奏感"),
]

WEIGHTS = {"click": 0.50, "emotion": 0.30, "information": 0.20}  # 默认值，rank_titles 可从 config 覆盖


# ── 核心检测 ──────────────────────────────────────────────────────────────────

EXPECTED_HITS = 2  # 默认值，rank_titles 可从 config 覆盖


def _detect(title: str, signal_dict: dict) -> tuple[float, list[str]]:
    """返回 (0~1 分数, 触发的 reason 列表)。"""
    hits = []
    for label, patterns in signal_dict.items():
        for p in patterns:
            is_regex = p.startswith(r"\d") or (len(p) > 2 and p[0] == "\\")
            if is_regex:
                if re.search(p, title):
                    hits.append(label)
                    break
            else:
                if p in title:
                    hits.append(label)
                    break
    score = min(len(hits) / EXPECTED_HITS, 1.0)
    return round(score, 3), hits


def _apply_penalties(title: str) -> tuple[float, list[str]]:
    total, reasons = 0.0, []
    for check, penalty, msg in PENALTY_RULES:
        if check(title):
            total += penalty
            reasons.append(msg)
    return round(total, 3), reasons


# ── 公开接口 ──────────────────────────────────────────────────────────────────

@dataclass
class TitleScore:
    title: str
    emotion: float
    information: float
    click: float
    penalty: float
    total: float
    reasons: list[str] = field(default_factory=list)
    penalty_reasons: list[str] = field(default_factory=list)


def score_title(title: str, weights: dict | None = None) -> TitleScore:
    w = weights or WEIGHTS
    e_score, e_hits = _detect(title, EMOTION_SIGNALS)
    i_score, i_hits = _detect(title, INFORMATION_SIGNALS)
    c_score, c_hits = _detect(title, CLICK_SIGNALS)
    pen, pen_reasons = _apply_penalties(title)

    raw = (w["click"] * c_score
           + w["emotion"] * e_score
           + w["information"] * i_score)
    total = round(max(0.0, min(1.0, raw + pen)), 3)

    reasons = []
    if e_hits:
        reasons.append(f"情绪信号：{' / '.join(e_hits)}")
    if i_hits:
        reasons.append(f"信息信号：{' / '.join(i_hits)}")
    if c_hits:
        reasons.append(f"点击信号：{' / '.join(c_hits)}")

    return TitleScore(
        title=title,
        emotion=e_score,
        information=i_score,
        click=c_score,
        penalty=pen,
        total=total,
        reasons=reasons,
        penalty_reasons=pen_reasons,
    )


def rank_titles(titles: list[dict], platform: str = "default") -> dict:
    """
    输入: [{"text": str, "style": str, ...}, ...]
    platform: "default" | "douyin" | "xiaohongshu" | "shipinhao"
    输出: {"best_title": str, "ranked": [...], "platform_config": {...}}
    """
    cfg = _load_scoring_config(platform)
    weights = cfg["weights"]
    scored = []
    for t in titles:
        s = score_title(t["text"], weights=weights)
        scored.append({
            "title": t["text"],
            "style": t.get("style_label", t.get("style", "")),
            "scores": {
                "emotion": s.emotion,
                "information": s.information,
                "click": s.click,
            },
            "penalty": s.penalty,
            "total_score": s.total,
            "reasons": s.reasons,
            "penalty_reasons": s.penalty_reasons,
        })

    scored.sort(key=lambda x: x["total_score"], reverse=True)
    return {
        "best_title": scored[0]["title"] if scored else "",
        "ranked_titles": scored,
        "platform_config": {"platform": platform, "weights": weights},
    }


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    samples = [
        {"text": "5个维度测评ChatGPT新功能，结论让我意外",       "style_label": "信息型"},
        {"text": "用了ChatGPT新功能以后，我再也回不去了（不是夸张）", "style_label": "情绪型"},
        {"text": "靠ChatGPT新功能，我把视频制作的时间压缩到了1小时",  "style_label": "结果型"},
    ]

    result = rank_titles(samples)
    print(f"\n推荐标题：{result['best_title']}\n{'═'*55}")
    for i, r in enumerate(result["ranked_titles"], 1):
        print(f"\n#{i} [{r['style']}]  总分 {r['total_score']:.2f}")
        print(f"   {r['title']}")
        print(f"   情绪 {r['scores']['emotion']:.2f} | 信息 {r['scores']['information']:.2f} | 点击 {r['scores']['click']:.2f}", end="")
        print(f"  扣分 {r['penalty']:.2f}" if r["penalty"] < 0 else "")
        for reason in r["reasons"]:
            print(f"   · {reason}")
        for reason in r["penalty_reasons"]:
            print(f"   ⚠ {reason}")
