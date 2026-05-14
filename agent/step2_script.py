"""
Step 2: Script Generation

Internal pipeline: call_llm -> safe_json_parse -> validate -> repair -> refine -> output

Providers:
  Primary:  DeepSeek deepseek-chat (OpenAI-compatible REST)
  Fallback: Groq llama-3.1-70b-versatile
"""
import sys
import os
import json
import re
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

from dotenv import load_dotenv
load_dotenv()

# ── Constants ─────────────────────────────────────────────────────────────────

_CONFIG_PATH = Path(__file__).parent.parent / "config" / "script_config.json"
_config_cache: dict | None = None

DURATION_RULES: dict[str, dict] = {
    "30s": {"scenes": 2, "word_min": 80,  "word_max": 100},
    "60s": {"scenes": 3, "word_min": 150, "word_max": 200},
    "90s": {"scenes": 4, "word_min": 220, "word_max": 280},
}

# ── Config ────────────────────────────────────────────────────────────────────

def _load_config() -> dict:
    global _config_cache
    if _config_cache is None:
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            _config_cache = json.load(f)
    return _config_cache


def _get_tone_desc(tone: str) -> str:
    return _load_config()["tone_descriptions"].get(tone, tone)


def _get_visual_style(tone: str, platform: str) -> str:
    styles = _load_config()["visual_styles"]
    return styles.get(tone, {}).get(platform, styles["default"])


# ── LLM Providers ─────────────────────────────────────────────────────────────

def _call_deepseek(system: str, user: str) -> str:
    import requests
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise ValueError("DEEPSEEK_API_KEY not set")
    resp = requests.post(
        "https://api.deepseek.com/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user",   "content": user},
            ],
            "max_tokens": 1200,
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _call_groq(system: str, user: str) -> str:
    from groq import Groq
    client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
    resp = client.chat.completions.create(
        model="llama-3.1-70b-versatile",
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        max_tokens=1200,
        temperature=0.7,
    )
    return resp.choices[0].message.content


def call_llm(system: str, user: str, provider: str = "auto") -> str:
    """Call LLM with automatic fallback: DeepSeek -> Groq."""
    if provider == "groq":
        return _call_groq(system, user)
    if provider == "deepseek":
        return _call_deepseek(system, user)
    try:
        return _call_deepseek(system, user)
    except Exception as e:
        print(f"  [script] DeepSeek failed ({type(e).__name__}: {e}), falling back to Groq")
        return _call_groq(system, user)


# ── Prompts ───────────────────────────────────────────────────────────────────

_SYSTEM = (
    "You are a Chinese short video script writer. "
    "Output valid JSON only — no markdown fences, no explanation, no extra text."
)


_CONTENT_TYPE_GUIDE = {
    "货带": (
        "Content type: product promotion / 货带带货\n"
        "Structure: Scene1=pain point or wow moment, Scene2=product features & proof, Scene3=price+value+urgency\n"
        "CTA must drive purchase action (e.g. 点击链接/评论区购买/限时优惠)."
    ),
    "探店": (
        "Content type: influencer restaurant visit / 达人探店\n"
        "Structure: Scene1=suspense hook (don't reveal location yet), Scene2=location reveal + must-order dish, Scene3=price, ambiance, overall verdict\n"
        "CTA must drive save/visit action (e.g. 收藏这条/评论区留地址)."
    ),
}


def _build_prompt(
    topic: str, tone_desc: str, duration: str,
    scene_count: int, word_min: int, word_max: int,
    platform: str, visual_style: str,
    content_type: str = "default",
) -> str:
    type_guide = _CONTENT_TYPE_GUIDE.get(content_type, "")
    type_section = f"\n{type_guide}\n" if type_guide else ""
    return f"""Write a short video script. Output only JSON.

Topic: {topic}
Tone: {tone_desc}
Duration: {duration} — exactly {scene_count} scenes, {word_min}–{word_max} Chinese chars total
Platform: {platform}
Visual style: {visual_style}{type_section}
Required JSON structure:
{{
  "hook": "<Chinese, ≤30 chars, grab attention in 3 seconds>",
  "visual_style": "{visual_style}",
  "body": [
    {{
      "scene": 1,
      "text": "<Chinese narration>",
      "image_prompt": "<English only, DALL-E compatible, consistent with visual_style>"
    }}
  ],
  "cta": "<Chinese call-to-action>",
  "word_count": <int>,
  "duration": "{duration}",
  "tone": "{tone_desc}"
}}

Hard rules:
- body must have exactly {scene_count} objects
- Every image_prompt must be English only (no Chinese characters)
- word_count = len(hook) + sum of len(scene.text) + len(cta)"""


def _build_repair_prompt(script: dict, duration: str, errors: list[str]) -> str:
    rules = DURATION_RULES[duration]
    return f"""Fix these issues in the script JSON. Output corrected JSON only.

Issues to fix:
{chr(10).join(f'- {e}' for e in errors)}

Requirements:
- body must have exactly {rules["scenes"]} scenes
- word_count must be {rules["word_min"]}–{rules["word_max"]} Chinese chars
- All image_prompt values must be English only (no Chinese characters)

Current script:
{json.dumps(script, ensure_ascii=False, indent=2)}"""


def _build_refine_prompt(script: dict, tone: str, platform: str) -> str:
    return f"""Review this video script. Score three dimensions (1–5):
1. hook_strength: Is the opening line immediately attention-grabbing?
2. info_density: Does the body deliver value efficiently?
3. platform_fit: Is it well-suited for {platform}?

If any score < 3, rewrite only that specific part. If all scores >= 3, return unchanged.

Output JSON:
{{
  "scores": {{"hook_strength": N, "info_density": N, "platform_fit": N}},
  "improved_script": <same structure as input, or null if no changes needed>
}}

Script to review:
{json.dumps(script, ensure_ascii=False, indent=2)}"""


# ── Parse ─────────────────────────────────────────────────────────────────────

def safe_json_parse(raw: str) -> dict | None:
    """Extract valid JSON from LLM output. Tries direct parse, then regex extraction."""
    try:
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        pass
    m = re.search(r'\{[\s\S]*\}', raw)
    if m:
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            pass
    return None


# ── Validate ──────────────────────────────────────────────────────────────────

_CN_RE = re.compile(r'[\u4e00-\u9fff\u3400-\u4dbf]')


def _count_chinese(text: str) -> int:
    return len(_CN_RE.findall(text))


def _has_chinese(text: str) -> bool:
    return bool(_CN_RE.search(text))


def validate_script(script: dict, duration: str) -> dict:
    """Returns {"ok": bool, "errors": list[str]}"""
    if not script:
        return {"ok": False, "errors": ["script is None or empty"]}

    rules = DURATION_RULES.get(duration, DURATION_RULES["60s"])
    errors = []

    for field in ("hook", "body", "cta", "visual_style"):
        if field not in script:
            errors.append(f"missing required field: {field}")

    if errors:
        return {"ok": False, "errors": errors}

    # scene count
    actual_scenes = len(script.get("body", []))
    if actual_scenes != rules["scenes"]:
        errors.append(
            f"scene count: expected {rules['scenes']}, got {actual_scenes}"
        )

    # recompute word_count from actual content
    actual_words = (
        _count_chinese(script.get("hook", ""))
        + sum(_count_chinese(s.get("text", "")) for s in script.get("body", []))
        + _count_chinese(script.get("cta", ""))
    )
    script["word_count"] = actual_words
    if not (rules["word_min"] <= actual_words <= rules["word_max"]):
        errors.append(
            f"word_count: expected {rules['word_min']}–{rules['word_max']}, got {actual_words}"
        )

    # image_prompt must be English only
    for s in script.get("body", []):
        prompt = s.get("image_prompt", "")
        if not prompt:
            errors.append(f"scene {s.get('scene')}: image_prompt is empty")
        elif _has_chinese(prompt):
            errors.append(f"scene {s.get('scene')}: image_prompt contains Chinese characters")

    return {"ok": len(errors) == 0, "errors": errors}


# ── Repair ────────────────────────────────────────────────────────────────────

def repair_script(script: dict, duration: str, errors: list[str]) -> dict:
    """Ask LLM to fix validation errors. Returns repaired script or original on failure."""
    print(f"  [script] repairing errors: {errors}")
    try:
        raw = call_llm(_SYSTEM, _build_repair_prompt(script, duration, errors))
    except Exception as e:
        print(f"  [script] repair LLM call failed: {e}")
        return script

    repaired = safe_json_parse(raw)
    if not repaired:
        print("  [script] repair parse failed, returning original")
        return script

    # always recompute word_count after repair
    repaired["word_count"] = (
        _count_chinese(repaired.get("hook", ""))
        + sum(_count_chinese(s.get("text", "")) for s in repaired.get("body", []))
        + _count_chinese(repaired.get("cta", ""))
    )
    repaired.setdefault("visual_style", script.get("visual_style", ""))
    return repaired


# ── Refine / Step 2.5 ─────────────────────────────────────────────────────────

def refine_script(script: dict, tone: str, platform: str) -> dict:
    """LLM self-evaluation: score hook/density/platform-fit, improve if any < 3."""
    try:
        raw = call_llm(_SYSTEM, _build_refine_prompt(script, tone, platform))
    except Exception as e:
        print(f"  [refine] LLM call failed: {e}, skipping")
        return script

    parsed = safe_json_parse(raw)
    if not parsed:
        return script

    scores = parsed.get("scores", {})
    score_str = " | ".join(f"{k}={v}" for k, v in scores.items())
    print(f"  [refine] scores: {score_str}")

    improved = parsed.get("improved_script")
    if improved and isinstance(improved, dict):
        print("  [refine] applied improvements")
        improved.setdefault("visual_style", script.get("visual_style", ""))
        return improved
    return script


# ── Deterministic Word Count Enforcement ─────────────────────────────────────

_EXPAND_PHRASES: dict[str, list[str]] = {
    "default": [
        "同时，在实际应用中，这种方式还能显著提升效率。",
        "尤其是在内容批量生产场景下，优势会更加明显。",
        "对于普通用户来说，上手成本极低，几乎零门槛。",
        "这一点在实际测试中得到了充分验证。",
        "值得注意的是，这种组合方案已被越来越多创作者采用。",
    ],
    "货带": [
        "用完真的回购了，根本停不下来。",
        "这个价位，找不到比这更值的了。",
        "身边朋友看到我状态，都来问我用什么。",
        "买了不会后悔，真的用了才知道有多好。",
        "这种效果我之前花大价钱都没达到过。",
    ],
    "探店": [
        "强烈推荐，来了不会失望的那种。",
        "这家店不踩雷，闭眼点都好吃。",
        "就冲这个性价比，值得专门跑一趟。",
        "吃完之后就在想下次什么时候再来。",
        "本地人都在藏的宝藏店，别不信。",
    ],
}


def enforce_word_count(script: dict, duration: str, content_type: str = "default") -> dict:
    """Deterministic post-LLM length control. Expands scene text if word_count < min."""
    rules = DURATION_RULES.get(duration, DURATION_RULES["60s"])
    min_words = rules["word_min"]
    current = script.get("word_count", 0)

    if current >= min_words or not script.get("body"):
        return script

    phrases = _EXPAND_PHRASES.get(content_type, _EXPAND_PHRASES["default"])
    phrase_idx = 0
    max_loops = 10
    scenes = script["body"]

    while current < min_words and phrase_idx < max_loops:
        scene = scenes[phrase_idx % len(scenes)]
        if isinstance(scene, dict):
            phrase = phrases[phrase_idx % len(phrases)]
            scene["text"] = scene.get("text", "") + phrase
            current += len(phrase)
        phrase_idx += 1

    script["word_count"] = current
    print(f"  [enforce] word_count after deterministic expand: {current}")
    return script


# ── Public API ────────────────────────────────────────────────────────────────

def generate_script(
    topic: str,
    tone: str = "干货",
    duration: str = "60s",
    platform: str = "douyin",
    content_type: str = "default",
    skip_refine: bool = False,
) -> dict:
    """
    Full pipeline: call_llm -> parse -> validate -> repair -> refine -> output

    Returns script dict. On total failure returns {"error": str, "topic": topic}.
    """
    rules = DURATION_RULES.get(duration, DURATION_RULES["60s"])
    tone_desc    = _get_tone_desc(tone)
    visual_style = _get_visual_style(tone, platform)

    user_prompt = _build_prompt(
        topic, tone_desc, duration,
        rules["scenes"], rules["word_min"], rules["word_max"],
        platform, visual_style,
        content_type=content_type,
    )

    # 1. Generate
    try:
        raw = call_llm(_SYSTEM, user_prompt)
    except Exception as e:
        return {"error": f"LLM call failed: {e}", "topic": topic}

    # 2. Parse
    script = safe_json_parse(raw)
    if not script:
        return {"error": "JSON parse failed after both providers", "topic": topic}

    script.setdefault("visual_style", visual_style)

    # 3. Validate
    check = validate_script(script, duration)
    if not check["ok"]:
        # 4. Repair (one attempt)
        script = repair_script(script, duration, check["errors"])
        check2 = validate_script(script, duration)
        if not check2["ok"]:
            print(f"  [script] post-repair issues (continuing best-effort): {check2['errors']}")

    # 5. Deterministic word count enforcement
    script = enforce_word_count(script, duration, content_type=content_type)

    # 6. Refine — Step 2.5
    if not skip_refine:
        script = refine_script(script, tone, platform)

    script["topic"]    = topic
    script["platform"] = platform
    return script


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    topic    = sys.argv[1] if len(sys.argv) > 1 else "ChatGPT新功能发布：可以直接生成视频了"
    tone     = sys.argv[2] if len(sys.argv) > 2 else "干货"
    duration = sys.argv[3] if len(sys.argv) > 3 else "60s"
    platform = sys.argv[4] if len(sys.argv) > 4 else "douyin"

    print(f"\n生成脚本 [{tone} / {duration} / {platform}]")
    print(f"话题: {topic}")
    print("─" * 60)

    script = generate_script(topic, tone, duration, platform)

    if "error" in script:
        print(f"[ERROR] {script['error']}")
        sys.exit(1)

    print(f"\n🎬 Hook\n  {script['hook']}")
    print(f"\n🎨 视觉风格\n  {script.get('visual_style', '')[:80]}")
    for scene in script.get("body", []):
        print(f"\n📹 场景 {scene['scene']}")
        print(f"  台词: {scene['text']}")
        print(f"  图片: {scene['image_prompt']}")
    print(f"\n📢 CTA\n  {script['cta']}")
    print(f"\n字数: {script.get('word_count')} | 时长: {duration} | 平台: {platform}")
