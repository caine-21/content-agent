# AI Content Production Agent

Automates short-video content creation for advertising and e-commerce teams. Input a keyword — get a complete content package ready for publishing.

## What it produces

From a single keyword input, the agent automatically delivers:

1. **Topic selection** — analyzes trending angles and picks the most relevant hook
2. **Script** — full narration script with shot-by-shot breakdown and image prompt suggestions
3. **Title variants** — multiple title options in different styles (curiosity / benefit / emotional)
4. **Ranked recommendation** — scores all titles and surfaces the best one with reasoning

## Who it's for

- **Content teams at agencies** — batch-produce scripts for multiple clients without scaling headcount
- **E-commerce operators** — generate product video briefs at scale for Douyin / Xiaohongshu
- **Solo creators** — compress a full content workflow into a single-person operation

## How it works

```
Keyword input
  └─ Topic Analyzer     scores relevance and trending potential
       └─ Script Generator   produces script + shot list + image prompts
            └─ Title Generator    outputs 3–5 variants per platform style
                 └─ Ranker        scores and recommends best title with reasoning
```

All steps run automatically. No manual handoff between stages.

## Platform support

- Douyin (抖音) style — fast hook, emotional payoff, strong CTA
- Xiaohongshu (小红书) style — lifestyle framing, soft sell, community tone

Output is structured JSON — plug directly into your publishing workflow or review dashboard.

## Quick start

```bash
# Install
pip install -r requirements.txt

# Add API keys
cp .env.example .env
# Add GROQ_API_KEY and/or ANTHROPIC_API_KEY

# Run
python pipeline.py
```

## Stack

Python · LangChain · Claude API · Groq API
