import gradio as gr
from agent.step1_topics import get_top_topics
from agent.step2_script import generate_script
from agent.step3_titles import generate_titles
from agent.step4_scoring import rank_titles

DIRECTIONS = ["AI工具测评", "AI短视频创作", "自媒体运营", "AI技术解读", "货带短视频", "达人探店"]
PLATFORMS  = ["douyin", "xiaohongshu", "shipinhao", "default"]
TONES      = ["干货", "情绪", "故事"]
DURATIONS  = ["60s", "30s", "90s"]


def run(direction, platform, tone, duration):
    try:
        topics = get_top_topics(direction, top_n=2)
        if not topics:
            return "⚠️ 该方向暂无匹配选题，请换一个账号方向。"

        output = ""
        for i, topic_item in enumerate(topics, 1):
            topic = topic_item["topic"]
            output += f"## 选题 {i}：{topic}\n"
            output += f"**推荐理由：** {' ｜ '.join(topic_item['reason'])}\n\n"

            script = generate_script(topic, tone=tone, duration=duration, platform=platform)
            if "error" not in script:
                output += f"**🎬 Hook：** {script.get('hook', '')}\n\n"
                for scene in script.get("body", []):
                    output += f"**📹 场景 {scene['scene']}：** {scene.get('text', '')}\n"
                    img = scene.get("image_prompt", "")
                    if img:
                        output += f"> 素材提示：{img}\n"
                    output += "\n"
                output += f"**📢 CTA：** {script.get('cta', '')}\n\n"
            else:
                output += f"_脚本生成失败：{script['error']}_\n\n"

            titles  = generate_titles(topic)
            ranking = rank_titles(titles, platform=platform)
            best    = ranking["best_title"]
            output += "**标题评分（前 3）：**\n"
            for r in ranking["ranked_titles"][:3]:
                star = "★" if r["title"] == best else "○"
                output += f"- {star} `{r['total_score']:.2f}` [{r['style']}] {r['title']}\n"
            output += f"\n**✅ 推荐标题：{best}**\n\n---\n\n"

        return output.strip()
    except Exception as e:
        return f"❌ 运行出错：{e}\n\n请确认已在 HF Spaces Secrets 中配置 `GROQ_API_KEY` 或 `DEEPSEEK_API_KEY`。"


with gr.Blocks(title="内容生产 Agent", theme=gr.themes.Soft()) as demo:
    gr.Markdown(
        "# 🎬 内容生产 Agent\n"
        "输入账号方向，自动完成：**选题分析 → 脚本生成 → 标题评分**，覆盖完整内容生产链路。"
    )
    with gr.Row():
        with gr.Column(scale=1):
            direction = gr.Dropdown(DIRECTIONS, value="AI工具测评", label="账号方向")
            platform  = gr.Dropdown(PLATFORMS,  value="douyin",    label="发布平台")
            tone      = gr.Dropdown(TONES,      value="干货",      label="脚本风格")
            duration  = gr.Dropdown(DURATIONS,  value="60s",       label="视频时长")
            btn = gr.Button("生成内容", variant="primary", size="lg")
        with gr.Column(scale=2):
            output = gr.Markdown(label="生成结果")

    btn.click(run, inputs=[direction, platform, tone, duration], outputs=output)

demo.launch()
