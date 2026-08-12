# 📬 GitHub Trending 周刊

**每周一更新 · 5 分钟看完本周 GitHub 值得关注的开源项目**

在线阅读：https://myjbjy.github.io/github-trending-weekly/

本仓库包含周刊的全部内容（`issues/`）和整套自动化脚本（`scripts/`）。周刊由 AI Agent 流水线全自动生成：每日抓取 GitHub Trending 数据，每周聚合生成并自动部署到 GitHub Pages，**全程零人工干预，每月 LLM 成本约 ¥5**。

## 仓库结构

```
├── index.html            # 周刊落地页（自动生成）
├── issues/               # 往期周刊（md + 自包含 html）
└── scripts/
    ├── fetch_trending.py # 抓取 GitHub Trending（日/周/月榜 + 6 语言分榜 → raw.json）
    ├── gen_weekly.py     # 聚合最近 7 天日报 → 周刊 md + html + 落地页
    └── deploy_weekly.sh  # 自动提交并推送到 GitHub Pages
```

## 快速复用（把这套流水线搬到你的数据源上）

### 1. 抓取与日报

```bash
python scripts/fetch_trending.py    # 生成 raw.json
```

日报环节（LLM 写趋势解读）可选：配置一个每日 cron，让 LLM 读取 raw.json 生成 `<日期>_GitHub_Trending.md` 存到仓库根目录。**周刊依赖这些日报文件作为历史数据源**（raw.json 每天被覆盖，日报 md 按天归档）。

### 2. 生成周刊

```bash
python scripts/gen_weekly.py        # 扫描最近 7 天日报 → 生成周刊 + 落地页
```

核心算法「本周新星」：`score = 出现天数 + Σ(1/当日排名)`，过滤单日爆火，保留持续霸榜的真实热门。

### 3. 部署

```bash
bash scripts/deploy_weekly.sh       # git commit + push，Pages 自动更新
```

Windows 下配置 Git Credential Manager（`git config --global credential.helper manager`）后，首次 push 完成 OAuth 授权，之后无人值守可静默推送。

### 4. 定时任务

推荐两个 cron（示例为 Hermes Agent 语法，其他调度器同理）：

| 任务 | 时间 | 命令 |
| --- | --- | --- |
| 日报 | 每天 09:00 | `python scripts/fetch_trending.py` + LLM 生成日报 |
| 周刊 | 每周一 09:30 | `python scripts/gen_weekly.py && bash scripts/deploy_weekly.sh` |

## 自定义

- **换数据源**：改 `fetch_trending.py` 的抓取逻辑，保持 `raw.json` 字段结构（owner/name/full/desc/lang/stars_today/stars_total/forks）即可
- **换周期**：`gen_weekly.py` 支持传天数参数（`python gen_weekly.py 7`）
- **换风格**：`gen_weekly.py` 里的 HTML 模板可整体替换

## License

MIT
