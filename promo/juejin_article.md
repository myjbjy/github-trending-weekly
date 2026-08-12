# 掘金技术文（长文）

> 发布位置：掘金 → 前端/后端/人工智能 任一板块（建议「人工智能」或「后端」）
> 标题建议不要超过 30 字
> 发布后把链接加到 V2EX 帖子的回复里，形成互引

---

## 标题

我用 AI Agent 搭了一条全自动内容流水线：GitHub 周刊零成本运营实录

## 正文

### 前言

每天打开 GitHub Trending 已经成了很多开发者的习惯。但有一个问题：**单日榜单的信息量太大、噪声太多**——今天的榜一可能只是因为某个大 V 转发了一下，明天就消失在榜单里。真正值得关注的，是那些**持续多日霸榜**的项目。

本文记录我是如何用 AI Agent（[Hermes Agent](https://github.com/NousResearch/hermes-agent)，Nous Research 开源的自我改进型 Agent 框架）搭出一条全自动流水线，每周一自动产出一份中文 GitHub 开源周刊。从数据抓取、聚合分析、内容生成到网页发布，**全程零人工干预**，每月 LLM 成本约几块钱。

先看效果：https://myjbjy.github.io/github-trending-weekly/

### 一、整体架构

```
┌─────────────────────────────────────────────────┐
│  每日 09:00  cron                                │
│  fetch_trending.py 抓取 GitHub Trending          │
│  （日/周/月榜 + 6 种语言分榜 → raw.json）          │
│  ↓                                              │
│  LLM（deepseek-v4-flash）读数据 → 生成日报 md     │
├─────────────────────────────────────────────────┤
│  每周一 09:30  cron                              │
│  gen_weekly.py 聚合最近 7 天日报 → 周刊 md+html   │
│  deploy_weekly.sh → git push → GitHub Pages      │
└─────────────────────────────────────────────────┘
```

核心设计决策：

1. **原始数据按天归档，而不是覆盖**——每天抓的 raw.json 会被第二天覆盖，所以真正的历史数据源是每天的日报 Markdown 文件。周刊的聚合逻辑直接解析这 7 份日报，而不是依赖实时抓取。
2. **周刊用纯脚本生成，零 token 成本**——只有日报环节调用 LLM（负责写趋势解读和润色），周刊完全用 Python 聚合生成。这样每周一发布不会产生任何 API 费用，也不会因为 LLM 抽风导致发布失败。
3. **产物双形态**——Markdown（给程序员）+ 自包含 HTML（给非技术读者，可直接发邮件/公众号，内联全部样式）。

### 二、关键算法：本周新星

GitHub 的 Trending weekly 榜是"过去一周涨星最多"，但它有滞后性。我用一个更简单的指标做「本周新星」：

```
score(仓库) = 出现天数 + Σ(1 / 当日排名)
```

- 出现天数：这个仓库在一周 7 天日报的 Daily 榜里出现了几天
- Σ(1/排名)：排名越靠前贡献越大（第 1 名加 1 分，第 10 名加 0.1 分）

这个加权方式天然过滤掉"单日爆火"的仓库——连续 3 天进榜第 5 名的仓库（score ≈ 3.6），比只在某天冲到第 1 的仓库（score = 1.0）更值得关注。

### 三、抓取与解析

GitHub Trending 没有公开 API，直接抓 HTML：

```python
def parse_trending(page):
    repos = []
    for art in re.split(r'<article', page)[1:]:
        m = re.search(r'<h2[^>]*>.*?href="/([^"]+)"', art, re.S)
        # 提取 owner/name、描述、语言、今日星标、总星、fork
        ...
    return repos
```

细节：
- 用浏览器 UA 伪装，避免 429
- 每个榜单间隔 1 秒请求，避免触发限流
- 日/周/月榜 + Python/TypeScript/JavaScript/Go/Rust/Java 六个语言分榜，共 9 个页面

### 四、定时任务（cron）踩坑记录

Hermes 的 cron 是自然语言调度，但有一个安全设计值得注意：**Agent 无法通过工具给 cron 任务设置模型/提供商**（防止 prompt injection 把无人值守任务的花费导向别处）。所以新建任务后要用 CLI 显式指定：

```bash
hermes cron edit <job_id> --model deepseek-v4-flash --provider deepseek
```

不指定的话，任务会回退到全局默认提供商——如果你的默认通道没余额，任务会直接失败。

### 五、自动部署

GitHub Pages 免费托管静态站，推送即更新：

```bash
# scripts/deploy_weekly.sh（全文就这几行）
cd "$(dirname "$0")/.."
git add -A
git commit -m "📬 周刊自动更新 $(date +%F)"
git push origin main
```

Windows 上 Git Credential Manager 缓存了 OAuth 凭据后，**无人值守的 git push 也能静默成功**，cron 环境下不需要任何交互。

### 六、成本与数据

| 环节 | 成本 | 说明 |
| --- | --- | --- |
| 每日抓取+聚合 | ¥0 | 纯脚本 |
| 日报 LLM 生成 | ~¥2-5/月 | deepseek-v4-flash 很便宜 |
| 周刊生成 | ¥0 | 纯脚本 |
| 托管 | ¥0 | GitHub Pages |
| **合计** | **约 ¥5/月** | |

### 七、还能怎么玩

这条流水线的价值在于**可复制**：把"GitHub Trending"换成任意数据源（RSS、股票、天气、招聘信息），把"周刊"换成"日报/周报/警报"，你就有了一个通用化的"数据 → 内容 → 发布"自动化骨架。我下一步计划：

- 按语言/领域分版（AI 版、前端版），垂直订阅
- 周刊加入"上周最值得读的 3 个仓库深度解读"
- 和邮件订阅服务（Buttondown 等）打通

### 结语

AI Agent 的价值不只是"帮你写代码"，而是**把一条完整的内容生产线变成无人值守的自动化系统**。当你的工具能稳定地每周自动产出东西时，它就已经是一个"产品"了——哪怕第一版很粗糙。

项目开源地址（含全部脚本）：
https://github.com/myjbjy/github-trending-weekly

---

## 附注（不要贴进正文）

- 掘金发布时选「后端」或「人工智能」标签，加上「AI Agent」「自动化」「GitHub」标签
- 配图建议：架构图（用文中 ASCII 图重画一张漂亮的）+ 周刊截图一张
- 发布后把链接同步到 V2EX 帖子的回复区
