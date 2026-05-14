import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

DATA_PATH = Path(__file__).parent.parent / "data" / "topics.json"

# 账号方向 → 相关标签映射
DIRECTION_TAG_MAP = {
    "AI工具测评": ["AI", "工具", "测评", "效率"],
    "AI短视频创作": ["AI", "创作", "短视频", "视频"],
    "自媒体运营": ["创作", "运营", "短视频", "爆款", "IP"],
    "AI技术解读": ["AI", "技术", "工具", "ChatGPT"],
    "货带短视频": ["货带", "带货", "产品", "好物", "推荐"],
    "达人探店": ["探店", "餐厅", "美食", "打卡", "种草"],
}


def load_topics() -> list[dict]:
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def match_score(topic_tags: list[str], direction_tags: list[str]) -> int:
    return len(set(topic_tags) & set(direction_tags))


def build_reason(topic: dict, score: int, direction_tags: list[str]) -> list[str]:
    matched = set(topic["tags"]) & set(direction_tags)
    reasons = [
        f"热度高（heat={topic['heat']}）",
        f"标签匹配（{' / '.join(matched)}）",
    ]
    if "测评" in topic["tags"]:
        reasons.append("适合结构化对比展示（evaluation 场景强）")
    elif "创作" in topic["tags"] or "短视频" in topic["tags"]:
        reasons.append("适合短视频创作者直接复用")
    elif "运营" in topic["tags"] or "爆款" in topic["tags"]:
        reasons.append("直接影响播放/涨粉结果，用户感知强")
    return reasons


def get_top_topics(direction: str, top_n: int = 3) -> list[dict]:
    direction_tags = DIRECTION_TAG_MAP.get(direction, direction.split())
    topics = load_topics()

    scored = []
    for t in topics:
        score = match_score(t["tags"], direction_tags)
        if score == 0:
            continue
        scored.append({
            "topic": t["topic"],
            "heat": t["heat"],
            "match_score": score,
            "reason": build_reason(t, score, direction_tags),
            "_sort_key": t["heat"] * 0.6 + score * 10,
        })

    scored.sort(key=lambda x: x["_sort_key"], reverse=True)

    result = []
    for item in scored[:top_n]:
        result.append({
            "topic": item["topic"],
            "reason": item["reason"],
        })
    return result


if __name__ == "__main__":
    direction = sys.argv[1] if len(sys.argv) > 1 else "AI工具测评"
    print(f"\n账号方向：{direction}\n{'─'*40}")

    results = get_top_topics(direction)
    for i, r in enumerate(results, 1):
        print(f"\n选题 {i}：{r['topic']}")
        for reason in r["reason"]:
            print(f"  · {reason}")
