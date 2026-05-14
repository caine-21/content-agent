"""
content-agent pipeline 入口

用法:
    python pipeline.py                                     # 默认配置
    python pipeline.py --direction AI工具测评
    python pipeline.py --direction 自媒体运营 --platform xiaohongshu
    python pipeline.py --direction AI短视频创作 --platform douyin --tone 情绪 --duration 60s
    python pipeline.py --direction AI工具测评 --top 1 --skip-script   # 跳过脚本生成（快速预览）
"""
import sys
import json
import argparse

sys.stdout.reconfigure(encoding='utf-8')

from agent.step1_topics import get_top_topics
from agent.step2_script import generate_script
from agent.step3_titles import generate_titles
from agent.step4_scoring import rank_titles, _load_scoring_config

PLATFORM_LABEL = {
    "default":      "默认",
    "douyin":       "抖音",
    "xiaohongshu":  "小红书",
    "shipinhao":    "视频号",
}

STYLE_PREF_LABEL = {
    "情绪优先":  "emotional",
    "信息优先":  "informational",
    "结果优先":  "result",
    None:        None,
}

TONE_LABEL = {
    "干货": "干货",
    "情绪": "情绪",
    "故事": "故事",
}


def _print_config(config: dict) -> None:
    cfg = _load_scoring_config(config["platform"])
    w = cfg["weights"]
    print("\n┌─ 当前策略 " + "─" * 48)
    print(f"│  账号方向   {config['direction']}")
    print(f"│  平台       {PLATFORM_LABEL.get(config['platform'], config['platform'])}")
    print(f"│  脚本风格   {config.get('tone', '干货')} / {config.get('duration', '60s')}")
    print(f"│  标题偏好   {config.get('style_preference') or '全部生成'}")
    print(f"│  目标受众   {config.get('target_audience', '未指定')}")
    print(f"│  评分权重   点击 {w['click']} / 情绪 {w['emotion']} / 信息 {w['information']}")
    print("└" + "─" * 59)


def _print_script(script: dict) -> None:
    if "error" in script:
        print(f"  [脚本] 生成失败: {script['error']}")
        return
    print(f"\n  🎬 Hook: {script.get('hook', '')}")
    for scene in script.get("body", []):
        print(f"  📹 场景{scene['scene']}: {scene.get('text', '')}")
        print(f"       图片: {scene.get('image_prompt', '')}")
    print(f"  📢 CTA: {script.get('cta', '')}")
    print(f"  字数: {script.get('word_count', 'N/A')} | 视觉风格: {script.get('visual_style', '')[:50]}...")
    print("\n  [DEBUG] 完整 script JSON:")
    print(json.dumps(script, indent=2, ensure_ascii=False))
    if script.get("error"):
        print("❌ Script generation failed:", script["error"])
    if isinstance(script.get("body"), list) and len(script["body"]) == 0:
        print("⚠️ Script body is empty list")
    if any(not isinstance(scene, dict) or not scene.get("image_prompt") for scene in script.get("body", [])):
        print("⚠️ Some scenes missing or invalid image_prompt")


def run(config: dict) -> None:
    _print_config(config)

    direction    = config["direction"]
    platform     = config.get("platform", "default")
    tone         = config.get("tone", "干货")
    duration     = config.get("duration", "60s")
    style_pref   = STYLE_PREF_LABEL.get(config.get("style_preference"))
    top_n        = config.get("top_topics", 3)
    skip_script  = config.get("skip_script", False)
    content_type = config.get("content_type", "default")

    topics = get_top_topics(direction, top_n=top_n)
    used_templates: set = set()

    for topic_item in topics:
        topic = topic_item["topic"]
        print(f"\n{'═' * 60}")
        print(f"选题：{topic}")
        print(f"理由：{' | '.join(topic_item['reason'])}")
        print("─" * 60)

        # Step 2: Script
        if not skip_script:
            print("\n[Step 2] 生成脚本...")
            script = generate_script(topic, tone=tone, duration=duration, platform=platform, content_type=content_type)
            _print_script(script)
        else:
            script = {}

        # Step 3+4: Titles
        print("\n[Step 3+4] 生成并评分标题...")
        titles  = generate_titles(topic, style_preference=style_pref, used_templates=used_templates)
        ranking = rank_titles(titles, platform=platform)

        best = ranking["best_title"]
        for r in ranking["ranked_titles"]:
            marker = "★" if r["title"] == best else " "
            print(f" {marker} [{r['style']}] 总分 {r['total_score']:.2f}  {r['title']}")
            for reason in r["reasons"]:
                print(f"      · {reason}")
            for p in r["penalty_reasons"]:
                print(f"      ⚠ {p}")

        print(f"\n  → 推荐标题：{best}")


def _parse_args() -> dict:
    parser = argparse.ArgumentParser(description="内容生产 Agent")
    parser.add_argument("--direction",    default="AI工具测评")
    parser.add_argument("--platform",     default="default",
                        choices=["default", "douyin", "xiaohongshu", "shipinhao"])
    parser.add_argument("--tone",         default="干货",
                        choices=["干货", "情绪", "故事"])
    parser.add_argument("--duration",     default="60s",
                        choices=["30s", "60s", "90s"])
    parser.add_argument("--style",        default=None,
                        choices=["情绪优先", "信息优先", "结果优先"])
    parser.add_argument("--audience",     default=None)
    parser.add_argument("--top",          type=int, default=3)
    parser.add_argument("--skip-script",  action="store_true",
                        help="跳过脚本生成（快速预览选题+标题）")
    parser.add_argument("--type",         default="default",
                        choices=["default", "货带", "探店"],
                        help="视频类型：货带短视频 / 达人探店")
    parser.add_argument("--config",       default=None,
                        help="JSON 配置文件路径，覆盖所有参数")
    args = parser.parse_args()

    if args.config:
        with open(args.config, encoding="utf-8") as f:
            return json.load(f)

    return {
        "direction":        args.direction,
        "platform":         args.platform,
        "tone":             args.tone,
        "duration":         args.duration,
        "style_preference": args.style,
        "target_audience":  args.audience,
        "top_topics":       args.top,
        "skip_script":      args.skip_script,
        "content_type":     args.type,
    }


if __name__ == "__main__":
    run(_parse_args())
