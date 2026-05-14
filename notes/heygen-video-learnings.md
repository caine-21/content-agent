# HeyGen 货带视频制作经验

## 工具选择

**Video Agent > Avatar Videos**
- Video Agent 一句 prompt 自动选 Avatar/Voice/Style，更快
- Avatar Videos 需要手动配每个参数，适合精细控制
- 免费账号：2次 Video Agent 生成机会；Avatar Videos 次数更多但质量控制更难

**下载限制**
- 免费账号不能下载，用 **Share 链接**直接发给对方
- 备选：`Win + G` 屏幕录制播放画面

---

## 脚本写法原则（避坑）

| 避免 | 改成 | 原因 |
|---|---|---|
| 毛孔都细了 | 皮肤状态变化明显 | 功效宣称，平台风险 |
| 比大牌还管用 | 价格很友好 | 对比营销风险 |
| 错过就没有了 | 最近刚好有限时活动 | 容易演成电视购物感 |
| 真的变了 | 状态变化特别明显 | 太硬广，降低真实感 |

**目标语感：** 抖音 3W赞素人护肤口播，不是 AI 广告片

---

## Prompt 结构（Video Agent 最优版）

```
1. 开头：格式 + 语言 + 类型（60s vertical 9:16 Mandarin Chinese Douyin-style）
2. Avatar：亚裔女性，20s末，自然真实，UGC达人感
3. Visual style：白/奶油背景，产品特写，jump cut 3-5s，中文字幕+文字overlay
4. Voice & Audio（声学约束）← 关键，直接影响真实感
5. Background music：抖音风轻音乐，低于台词音量
6. 每个 Scene：Camera描述 + 台词 + Text overlay
7. Additional：禁止屏幕英文、产品每场景可见、UGC手持感
```

**注意：** "Do not use English text anywhere on screen" 放在开头，模型遵守率更高

---

## 声学约束模块（直接复用）

```
Voice & Audio:
Mandarin Chinese female voice, late 20s. Natural conversational tone — not announcer-style, not robotic. Slight smile in voice, warm and friendly. Moderate speaking speed (~1.1x normal). Emotional curve: Hook = slightly excited → Results = confident & relaxed → CTA = soft persuasive. Clean smartphone UGC sound quality, slight room ambience, no studio echo. Do NOT use exaggerated advertisement intonation. Do NOT sound like TV shopping host. Tone like sharing skincare experience with a close friend.
```

---

## Style 选择

- **选：** 笑容女生暖色 UGC 风（All Styles 第一排第四个）
- **不选：** Retro Tech / Cross-Stitch / Cinematic / Print 类，货带用了跑调

---

## 已知问题（2026-05-08 首次生成）

- 语速偏慢，情绪感不足
- 发音有轻微问题
- → 下次迭代：在 Voice 约束里加 "speak at natural fast-paced Douyin speed, energetic and expressive"

---

## 完整流程

```
content-agent pipeline（--type 货带 --tone 情绪）
    → 脚本 JSON（hook / scenes / image_prompt / cta）
    → 提取台词 + 按场景分组
    → 写 HeyGen Video Agent prompt（参考上面结构）
    → 选 UGC Style → 生成
    → Share 链接发给对方
```
