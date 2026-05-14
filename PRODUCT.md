# Content Agent — 产品方案

## 系统定位

AI 短视频内容生产全链路 Agent：从选题到脚本到标题，全程参数化、可配置、Human-in-the-loop。

不是全自动发布工具，是让运营团队把"选题→内容包"这条流程从 2 小时压到 5 分钟的半自动系统。

---

## 解决的问题

**目标用户：** 需要规模化产出短视频内容的运营团队（货带账号、探店账号、品牌号）

**当前痛点：**
- 选题靠刷（30 min/条）
- 脚本靠经验（结构不稳定、不可复用）
- 标题靠感觉（无法对比多版本、无决策依据）

**系统做什么：**
```
账号方向 + 内容类型
    → Step 1: 热点筛选 + 选题理由
    → Step 2: 脚本生成（hook / 分场景 / CTA + 图片 prompt）
    → Step 3: 多风格标题生成（信息型 / 情绪型 / 结果型）
    → Step 4: 可解释评分 + 推荐
```

---

## 支持内容类型

| 类型 | 结构 | 命令 |
|---|---|---|
| **货带短视频** | 痛点→产品特点+效果→价格+限时CTA | `--type 货带` |
| **达人探店** | 悬念开场→地点揭晓+必点推荐→价格感知+打卡CTA | `--type 探店` |
| **AI工具测评** | 问题场景→对比测试→结论+推荐 | `--type default` |

---

## 架构

```
Step 1  热点筛选         agent/step1_topics.py
        热点池 → 标签匹配 → heat 排序 → Top N 选题 + 选择理由

Step 2  脚本生成         agent/step2_script.py
        call_llm("auto")
          └── DeepSeek deepseek-chat（primary）
          └── Groq llama-3.1-70b（fallback，自动切换）
                ↓
        safe_json_parse()       # 直接解析 + regex 兜底
                ↓
        validate_script()       # scene数 / 字数 / image_prompt英文校验
                ↓ (errors)
        repair_script()         # LLM 修复一次
                ↓
        enforce_word_count()    # deterministic expand，字数下限保证
                ↓
        refine_script()         # Step 2.5: hook/密度/平台适配自评，<3才改写
                ↓
        输出完整脚本 JSON

Step 3  标题生成         agent/step3_titles.py
        话题类型分类 → 模板多样性控制 → 信息型 / 情绪型 / 结果型

Step 4  可解释评分       agent/step4_scoring.py
        情绪信号 / 信息密度 / 点击诱因 → 平台权重加权 → 总分 + reason + penalty
```

**双 provider 自动 fallback：** DeepSeek 失败时自动切换 Groq，无需人工干预。

---

## 脚本输出结构

```json
{
  "hook": "深圳人均80的日料，我吃了三碗饭！",
  "visual_style": "dynamic close-up face shots, vivid saturated colors...",
  "body": [
    {
      "scene": 1,
      "text": "中文旁白台词",
      "image_prompt": "English DALL-E prompt, consistent with visual_style"
    }
  ],
  "cta": "收藏这条，评论区留地址我发定位！",
  "word_count": 161,
  "duration": "60s",
  "platform": "douyin"
}
```

`image_prompt` 字段可直接接 DALL-E 3 / Stable Diffusion 生成配图，或接 HeyGen 做 AI 视频。

---

## 可配置参数

| 参数 | 选项 |
|---|---|
| `--direction` | 货带短视频 / 达人探店 / AI工具测评 / 自媒体运营 |
| `--type` | 货带 / 探店 / default |
| `--platform` | douyin / xiaohongshu / shipinhao / default |
| `--tone` | 干货 / 情绪 / 故事 |
| `--duration` | 30s / 60s / 90s |
| `--top` | N（处理前 N 个选题） |

---

## 关键设计决策

**为什么把字数控制移出 LLM 生成阶段：**
LLM 在长度约束上不稳定，repair 处理结构问题，enforce 用 deterministic expand 保证字数下限，两层分工，不依赖 LLM 听话。

**为什么加 refine（Step 2.5）：**
LLM 自评 hook_strength / info_density / platform_fit，<3 才定向改写。加了 reflection 层，输出质量更稳定，且保留了可解释性。

**Half-automation 原则：**
系统不替代人的判断，只压缩决策成本。最终选题、标题、脚本用哪条，运营保留决定权。

---

## 扩展路线（已设计，待实现）

```
Step 5  图片生成    DALL-E 3 或 mock 模式（Pillow 占位图）
Step 6  内容包      output/YYYYMMDD_HHMMSS/content.json + content.md + images/
        Supabase    写入 content_log 表，Dashboard 读取
        FastAPI     POST /generate，供 n8n / Make webhook 调用
        Dashboard   监控内容产出状态 / 创作者绩效 / 发布日志
```

---

## 当前局限

- 热点池为静态数据（35 条），尚未接入实时热榜 API
- 标题评分为规则信号检测，非 ML 模型，对新兴句式覆盖有滞后
- Step 5–8 尚未实现（图片生成 / 内容包 / 发布日志 / Dashboard）
