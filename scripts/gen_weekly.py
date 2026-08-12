#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Trending 周刊生成器（订阅制 newsletter 的核心产物）。

输入:
  1. <GitHubTrending>/*_GitHub_Trending.md  最近 N 天的日报文件（历史数据的唯一来源，raw.json 会被每天覆盖）
  2. <GitHubTrending>/raw.json              当天的抓取数据（取 weekly 榜作为"本周热榜"）

输出（写入 <GitHubTrending>/newsletter/issues/）:
  - <YYYY-W##>_GitHub_Trending_Weekly.md    Markdown 版周刊
  - <YYYY-W##>_GitHub_Trending_Weekly.html  自包含 HTML 版（内联 CSS，可直接分享/发邮件/发公众号）
  - latest.json                             周刊元数据 + 往期列表（供订阅入口使用）

用法: python gen_weekly.py [天数]
"""
import json
import os
import re
import sys
import datetime

# 仓库根 = 脚本目录的上级（git 仓库根即内容根：README/index.html/issues 都在这里）
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEWS_DIR = BASE  # 周刊内容直接位于仓库根
ISSUES_DIR = os.path.join(NEWS_DIR, "issues")
LOOKBACK_DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 7


# ---------- 解析日报 ----------

def parse_report(path):
    """解析一份日报 md，返回 {daily: [...], weekly: [...], monthly: [...], insight: str}"""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    sections = re.split(r"\n(?=## )", text)
    out = {"daily": [], "weekly": [], "monthly": [], "insight": ""}
    for sec in sections:
        title_m = re.match(r"## (.+)", sec)
        if not title_m:
            continue
        title = title_m.group(1)
        rows = []
        for line in sec.splitlines():
            line = line.strip()
            if not line.startswith("|"):
                continue
            parts = [p.strip() for p in line.strip("|").split("|")]
            if not parts or not re.match(r"^\d+$", parts[0]):
                continue  # 表头或分隔线
            m = re.search(r"\[([^\]]+)\]\(https://github\.com/([^)]+)\)", parts[1])
            if not m:
                continue
            owner, name = m.group(2).strip("/").split("/") if "/" in m.group(2) else (m.group(2), "")
            repo = {
                "rank": int(parts[0]),
                "full": f"{owner}/{name}",
                "desc": parts[2] if len(parts) > 2 else "",
            }
            # 7 列 = daily（含今日星标），6 列 = weekly/monthly
            if len(parts) >= 7:
                repo.update(lang=parts[3], stars_today=parts[4], stars_total=parts[5], forks=parts[6])
            elif len(parts) == 6:
                repo.update(lang=parts[3], stars_total=parts[4], forks=parts[5])
            rows.append(repo)
        if "今日趋势" in title:
            out["daily"] = rows
        elif "本周趋势" in title:
            out["weekly"] = rows
        elif "本月趋势" in title:
            out["monthly"] = rows
        elif "趋势解读" in title:
            # 收集解读要点（- 开头的行）
            out["insight"] = "\n".join(l.strip() for l in sec.splitlines() if l.strip().startswith("- "))
    return out


def list_daily_reports(days):
    """返回最近 days 天内的日报文件路径（按日期排序）。"""
    files = [f for f in os.listdir(BASE) if re.match(r"^\d{4}-\d{2}-\d{2}_GitHub_Trending\.md$", f)]
    files.sort(reverse=True)
    out = []
    cutoff = datetime.date.today() - datetime.timedelta(days=days)
    for fn in files:
        d = datetime.date.fromisoformat(fn[:10])
        if d >= cutoff:
            out.append((d, os.path.join(BASE, fn)))
    return sorted(out, key=lambda x: x[0])


# ---------- 聚合 ----------

def fmt_stars(n):
    try:
        n = int(str(n).replace(",", "").replace("k", "000").replace(".", "")) if "k" not in str(n) else n
    except (ValueError, TypeError):
        return n
    if isinstance(n, str):
        return n
    if n >= 10000:
        return f"{n/1000:.1f}k"
    return str(n)


def star_value(s):
    """'12.3k' -> 12300, '456' -> 456, '-' -> 0"""
    if not s or s == "-":
        return 0
    try:
        if s.lower().endswith("k"):
            return int(float(s[:-1]) * 1000)
        return int(s.replace(",", ""))
    except (ValueError, TypeError):
        return 0


def aggregate(days_data):
    """days_data: [(date, parsed_report)] -> 聚合结果"""
    stats = {}  # full -> {days: set(), ranks: [], total_stars: max, langs: set()}
    daily_tops = []  # [(date, top3 repos)]
    for d, rep in days_data:
        tops = []
        for r in rep["daily"][:3]:
            tops.append(r)
        daily_tops.append((d, tops))
        for r in rep["daily"]:
            s = stats.setdefault(r["full"], {"days": set(), "ranks": [], "total_stars": 0, "langs": set()})
            s["days"].add(d)
            s["ranks"].append(r["rank"])
            if r.get("lang") and r["lang"] != "-":
                s["langs"].add(r["lang"])
            tv = star_value(r.get("stars_total"))
            if tv > s["total_stars"]:
                s["total_stars"] = tv
    # 得分：出现天数 + 排名加权（排名越靠前分越高）
    for full, s in stats.items():
        s["score"] = len(s["days"]) + sum(1.0 / r for r in s["ranks"])
        s["appear_days"] = len(s["days"])
    stars = sorted(stats.items(), key=lambda kv: kv[1]["score"], reverse=True)
    return {"stats": stats, "stars": stars, "daily_tops": daily_tops}


def lang_distribution(weekly_repos):
    dist = {}
    for r in weekly_repos:
        lang = r.get("lang") or "其他"
        if lang == "-":
            lang = "其他"
        dist[lang] = dist.get(lang, 0) + 1
    return sorted(dist.items(), key=lambda kv: kv[1], reverse=True)


# ---------- 输出 ----------

def render_md(meta, stars, weekly, daily_tops, lang_dist, insights):
    L = []
    L.append(f"# 📬 GitHub Trending 周刊 · {meta['period']}")
    L.append("")
    L.append(f"**刊号：** {meta['issue']} ｜ **统计周期：** {meta['range']} ｜ **数据来源：** github.com/trending")
    L.append("")
    L.append(f"> 数据不足说明：本周仅有 {meta['report_days']} 天日报数据（需要 7 天完整数据），榜单为部分数据聚合。")
    L.append("")
    L.append("---")
    L.append("")
    L.append("## 🏆 本周新星（连续霸榜仓库 · Top 15）")
    L.append("")
    L.append("> 根据一周内每日 Trending 榜的**出现天数与排名**加权聚合，最能代表本周真实热度。")
    L.append("")
    L.append("| # | 仓库 | 连续上榜 | 语言 | ⭐总星 |")
    L.append("| --- | --- | --- | --- | --- |")
    for i, (full, s) in enumerate(stars[:15], 1):
        lang = next(iter(s["langs"]), "-")
        L.append(f"| {i} | [{full}](https://github.com/{full}) | {s['appear_days']} 天 | {lang} | {fmt_stars(s['total_stars'])} |")
    L.append("")
    L.append(f"## 🔥 本周热榜（GitHub Weekly · Top {len(weekly)}）")
    L.append("")
    L.append("| # | 仓库 | 简介 | 语言 | ⭐总星 | 🍴Fork |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for i, r in enumerate(weekly[:20], 1):
        desc = (r.get("desc") or "-").replace("|", "\\|")[:70]
        lang = r.get("lang") or "-"
        L.append(f"| {i} | [{r['full']}](https://github.com/{r['full']}) | {desc} | {lang} | {fmt_stars(r.get('stars_total'))} | {r.get('forks') or '-'} |")
    L.append("")
    L.append("## 📊 本周热门语言分布（Weekly 榜）")
    L.append("")
    for lang, cnt in lang_dist:
        bar = "█" * cnt
        L.append(f"- {lang}: {cnt} 个 {bar}")
    L.append("")
    L.append("## 📅 每日速览（各日 Top 1）")
    L.append("")
    for d, tops in daily_tops:
        if tops:
            L.append(f"- **{d.strftime('%m-%d')}**：{tops[0]['full']}" + (f" — {tops[0]['desc'][:50]}" if tops[0].get("desc") else ""))
    L.append("")
    L.append("## 🔍 趋势解读")
    L.append("")
    if insights:
        for line in insights:
            L.append(f"- {line.lstrip('- ').strip()}")
    else:
        L.append("- （数据积累中，暂无可用的日报趋势解读）")
    L.append("")
    L.append("---")
    L.append("")
    L.append(f"*本刊由 Hermes Agent 自动生成 · 数据来自 GitHub Trending · {meta['generated']}*")
    L.append("")
    return "\n".join(L)


def render_html(meta, stars, weekly, daily_tops, lang_dist, insights):
    def esc(s):
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    star_rows = "".join(
        f"<tr><td>{i}</td><td><a href='https://github.com/{esc(full)}'>{esc(full)}</a></td>"
        f"<td><span class='badge'>{s['appear_days']}天</span></td>"
        f"<td>{esc(next(iter(s['langs']), '-'))}</td><td>{esc(fmt_stars(s['total_stars']))}</td></tr>"
        for i, (full, s) in enumerate(stars[:15], 1))
    hot_rows = "".join(
        f"<tr><td>{i}</td><td><a href='https://github.com/{esc(r['full'])}'>{esc(r['full'])}</a></td>"
        f"<td class='desc'>{esc((r.get('desc') or '-')[:70])}</td>"
        f"<td>{esc(r.get('lang') or '-')}</td><td>{esc(fmt_stars(r.get('stars_total')))}</td>"
        f"<td>{esc(r.get('forks') or '-')}</td></tr>"
        for i, r in enumerate(weekly[:20], 1))
    maxc = max((c for _, c in lang_dist), default=1)
    bars = "".join(
        f"<div class='lang-row'><span class='lang-name'>{esc(l)}</span>"
        f"<div class='lang-bar'><div class='lang-fill' style='width:{c/maxc*100:.0f}%'></div></div>"
        f"<span class='lang-cnt'>{c}</span></div>"
        for l, c in lang_dist)
    tops = "".join(
        f"<div class='day'><span class='day-date'>{d.strftime('%m-%d')}</span>"
        f"<a href='https://github.com/{esc(tops[0]['full'])}'>{esc(tops[0]['full'])}</a>"
        + (f"<span class='day-desc'>{esc(tops[0]['desc'][:60])}</span>" if tops[0].get("desc") else "")
        + "</div>"
        for d, tops in daily_tops if tops)
    insight_html = "".join(f"<li>{esc(line.lstrip('- ').strip())}</li>" for line in insights) if insights else "<li>数据积累中，暂无可用的日报趋势解读。</li>"
    note = (f"<div class='note'>⚠️ 本周仅有 {meta['report_days']} 天日报数据，榜单为部分数据聚合，数据积累满 7 天后自动完整。</div>"
            if meta["report_days"] < 7 else "")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GitHub Trending 周刊 · {esc(meta['period'])}</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", "Microsoft YaHei", Roboto, Helvetica, Arial, sans-serif;
         margin: 0; background: #f6f8fa; color: #1f2328; line-height: 1.6; }}
  .wrap {{ max-width: 860px; margin: 0 auto; padding: 32px 20px 60px; }}
  h1 {{ font-size: 26px; margin: 0 0 4px; }}
  .meta {{ color: #57606a; font-size: 13px; margin-bottom: 16px; }}
  .note {{ background: #fff8c5; border: 1px solid #f0d95c; border-radius: 6px; padding: 10px 14px; font-size: 13px; margin-bottom: 24px; }}
  h2 {{ font-size: 20px; margin: 36px 0 12px; padding-bottom: 6px; border-bottom: 1px solid #d8dee4; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d8dee4; border-radius: 8px; overflow: hidden; font-size: 14px; }}
  th {{ background: #f6f8fa; text-align: left; padding: 8px 12px; border-bottom: 1px solid #d8dee4; font-weight: 600; }}
  td {{ padding: 8px 12px; border-bottom: 1px solid #eaeef2; }}
  tr:last-child td {{ border-bottom: none; }}
  td a {{ color: #0969da; text-decoration: none; font-weight: 600; }}
  td a:hover {{ text-decoration: underline; }}
  .badge {{ display: inline-block; background: #ddf4ff; color: #0969da; border-radius: 12px; padding: 1px 10px; font-size: 12px; font-weight: 600; }}
  .desc {{ color: #57606a; font-size: 13px; }}
  .lang-row {{ display: flex; align-items: center; gap: 12px; margin: 8px 0; }}
  .lang-name {{ width: 110px; font-size: 14px; font-weight: 600; }}
  .lang-bar {{ flex: 1; background: #eaeef2; border-radius: 4px; height: 14px; overflow: hidden; }}
  .lang-fill {{ background: #0969da; height: 100%; border-radius: 4px; }}
  .lang-cnt {{ width: 40px; text-align: right; color: #57606a; font-size: 13px; }}
  .day {{ display: flex; align-items: baseline; gap: 12px; padding: 6px 0; border-bottom: 1px dashed #eaeef2; font-size: 14px; }}
  .day-date {{ color: #57606a; font-size: 13px; width: 48px; }}
  .day a {{ color: #0969da; text-decoration: none; font-weight: 600; }}
  .day-desc {{ color: #57606a; font-size: 13px; }}
  .insight li {{ margin: 6px 0; }}
  footer {{ margin-top: 40px; color: #8c959f; font-size: 12px; text-align: center; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>📬 GitHub Trending 周刊</h1>
  <div class="meta">刊号 {esc(meta['issue'])} ｜ 统计周期 {esc(meta['range'])} ｜ 数据来源 github.com/trending</div>
  {note}
  <h2>🏆 本周新星（连续霸榜仓库 · Top 15）</h2>
  <table><thead><tr><th>#</th><th>仓库</th><th>连续上榜</th><th>语言</th><th>⭐总星</th></tr></thead><tbody>{star_rows}</tbody></table>
  <h2>🔥 本周热榜（GitHub Weekly · Top 20）</h2>
  <table><thead><tr><th>#</th><th>仓库</th><th>简介</th><th>语言</th><th>⭐总星</th><th>🍴Fork</th></tr></thead><tbody>{hot_rows}</tbody></table>
  <h2>📊 本周热门语言分布</h2>
  {bars}
  <h2>📅 每日速览（各日 Top 1）</h2>
  {tops}
  <h2>🔍 趋势解读</h2>
  <ul class="insight">{insight_html}</ul>
  <footer>本刊由 Hermes Agent 自动生成 · 数据来自 GitHub Trending · {esc(meta['generated'])}</footer>
</div>
</body>
</html>"""


def render_index(meta):
    """订阅落地页：产品介绍 + 往期目录（自动扫描 issues 目录）。"""
    issues = sorted([f for f in os.listdir(ISSUES_DIR) if f.endswith(".html")], reverse=True)
    if issues:
        rows = "\n".join(f"- **{f.split('_GitHub_Trending')[0]} 期** — [在线阅读](issues/{f}) ｜ [Markdown](issues/{f.replace('.html', '.md')})" for f in issues)
    else:
        rows = "- （数据积累中，首期将在积累满 7 天后发布）"
    return f"""# 📬 GitHub Trending 周刊

**每周一更新 · 5 分钟看完本周 GitHub 值得关注的开源项目**

GitHub Trending 周刊由 Hermes Agent 自动生成，聚合过去 7 天的 GitHub Trending 数据，帮你从每日信息洪流中提炼出真正值得关注的项目。

## 每期包含

- **🏆 本周新星** —— 一周内连续多日霸榜的仓库（加权聚合，代表真实热度而非单日偶然）
- **🔥 本周热榜** —— GitHub 官方 Weekly 榜 Top 20
- **📊 语言风向** —— 本周最热编程语言分布
- **📅 每日速览** —— 一周每日榜首一览
- **🔍 趋势解读** —— 本周 AI / 开源热点主线分析

## 往期

{rows}

## 订阅

当前以每周一自动发布到本地（newsletter/issues/），订阅渠道配置中：

- 📧 **邮件订阅** —— 即将开放（推荐，HTML 版可直接投递）
- 💬 **公众号 / 知识星球** —— 同步发布

*本刊由 Hermes Agent 自动生成 · 数据来源 github.com/trending*
"""


def render_index_html(meta):
    """HTML 版订阅落地页（GitHub Pages 用，自包含样式）。"""
    issues = sorted([f for f in os.listdir(ISSUES_DIR) if f.endswith(".html")], reverse=True)
    if issues:
        rows = "\n".join(
            f"<div class='issue'><span class='issue-no'>{f.split('_GitHub_Trending')[0]}</span>"
            f"<a href='issues/{f}'>在线阅读</a>"
            f"<a href='issues/{f.replace('.html', '.md')}' class='md'>Markdown</a></div>"
            for f in issues)
    else:
        rows = "<div class='issue'>数据积累中，首期将在积累满 7 天后发布</div>"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>📬 GitHub Trending 周刊</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", "Microsoft YaHei", Roboto, Helvetica, Arial, sans-serif;
         margin: 0; background: #f6f8fa; color: #1f2328; line-height: 1.6; }}
  .wrap {{ max-width: 760px; margin: 0 auto; padding: 48px 20px 60px; }}
  .hero {{ background: #fff; border: 1px solid #d8dee4; border-radius: 12px; padding: 32px; margin-bottom: 24px; }}
  h1 {{ font-size: 30px; margin: 0 0 8px; }}
  .tagline {{ color: #57606a; font-size: 16px; margin-bottom: 16px; }}
  .feat {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-top: 20px; }}
  .feat-item {{ background: #f6f8fa; border-radius: 8px; padding: 12px 14px; font-size: 14px; }}
  .feat-item b {{ display: block; margin-bottom: 2px; }}
  .feat-item span {{ color: #57606a; font-size: 13px; }}
  h2 {{ font-size: 18px; margin: 28px 0 12px; }}
  .issue {{ background: #fff; border: 1px solid #d8dee4; border-radius: 8px; padding: 12px 16px;
           margin: 8px 0; display: flex; align-items: center; gap: 16px; }}
  .issue-no {{ font-weight: 700; min-width: 90px; }}
  .issue a {{ color: #0969da; text-decoration: none; font-size: 14px; }}
  .issue a.md {{ color: #57606a; }}
  .issue a:hover {{ text-decoration: underline; }}
  .sub {{ background: #fff8c5; border: 1px solid #f0d95c; border-radius: 8px; padding: 16px 20px; font-size: 14px; margin-top: 24px; }}
  footer {{ margin-top: 40px; color: #8c959f; font-size: 12px; text-align: center; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <h1>📬 GitHub Trending 周刊</h1>
    <div class="tagline">每周一更新 · 5 分钟看完本周 GitHub 值得关注的开源项目</div>
    <div class="feat">
      <div class="feat-item"><b>🏆 本周新星</b><span>连续霸榜加权，真实热度</span></div>
      <div class="feat-item"><b>🔥 本周热榜</b><span>GitHub 官方 Weekly Top 20</span></div>
      <div class="feat-item"><b>📊 语言风向</b><span>本周热门语言分布</span></div>
      <div class="feat-item"><b>🔍 趋势解读</b><span>AI / 开源热点主线</span></div>
    </div>
  </div>
  <h2>📚 往期</h2>
  {rows}
  <div class="sub">📧 订阅渠道配置中：邮件订阅即将开放，公众号 / 知识星球同步发布。敬请期待。</div>
  <footer>本刊由 Hermes Agent 自动生成 · 数据来源 github.com/trending · 最后更新 {meta['generated']}</footer>
</div>
</body>
</html>"""


def main():
    os.makedirs(ISSUES_DIR, exist_ok=True)
    today = datetime.date.today()
    iso = today.isocalendar()
    issue = f"{iso[0]}-W{iso[1]:02d}"
    monday = today - datetime.timedelta(days=today.weekday())
    sunday = monday + datetime.timedelta(days=6)
    meta = {
        "issue": issue,
        "period": f"{monday.strftime('%m-%d')} ~ {sunday.strftime('%m-%d')}",
        "range": f"{monday.isoformat()} ~ {sunday.isoformat()}",
        "generated": today.isoformat(),
        "report_days": 0,
    }

    reports = list_daily_reports(LOOKBACK_DAYS)
    meta["report_days"] = len(reports)
    print(f"[i] 找到 {len(reports)} 天日报: {[str(d) for d, _ in reports]}")

    days_data = [(d, parse_report(p)) for d, p in reports]
    agg = aggregate(days_data)

    # insights：取最近一天日报的趋势解读
    insights = []
    for d, rep in reversed(days_data):
        if rep["insight"]:
            insights = [l for l in rep["insight"].split("\n") if l.strip()]
            break

    # weekly 热榜：优先 raw.json（当天抓取），兜底用最近一天日报的 weekly 段
    weekly = []
    raw_path = os.path.join(BASE, "raw.json")
    if os.path.exists(raw_path):
        try:
            with open(raw_path, encoding="utf-8") as f:
                raw = json.load(f)
            weekly = raw.get("weekly") or []
        except Exception as e:
            print(f"[w] raw.json 读取失败: {e}")
    if not weekly:
        for d, rep in reversed(days_data):
            if rep["weekly"]:
                weekly = rep["weekly"]
                break

    lang_dist = lang_distribution(weekly)

    md = render_md(meta, agg["stars"], weekly, agg["daily_tops"], lang_dist, insights)
    html = render_html(meta, agg["stars"], weekly, agg["daily_tops"], lang_dist, insights)

    md_path = os.path.join(ISSUES_DIR, f"{issue}_GitHub_Trending_Weekly.md")
    html_path = os.path.join(ISSUES_DIR, f"{issue}_GitHub_Trending_Weekly.html")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    # 元数据（供订阅入口使用）
    latest = {
        "issue": issue,
        "period": meta["period"],
        "range": meta["range"],
        "generated": meta["generated"],
        "report_days": meta["report_days"],
        "md": os.path.basename(md_path),
        "html": os.path.basename(html_path),
        "issues": sorted([f for f in os.listdir(ISSUES_DIR) if f.endswith(".html")], reverse=True),
    }
    with open(os.path.join(NEWS_DIR, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(latest, f, ensure_ascii=False, indent=1)

    # 订阅落地页（往期列表自动更新）
    index_path = os.path.join(NEWS_DIR, "index.md")
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(render_index(meta))
    print(f"[OK] {index_path}")
    # HTML 版落地页（GitHub Pages 部署用）
    index_html_path = os.path.join(NEWS_DIR, "index.html")
    with open(index_html_path, "w", encoding="utf-8") as f:
        f.write(render_index_html(meta))
    print(f"[OK] {index_html_path}")

    print(f"[OK] {md_path}")
    print(f"[OK] {html_path}")
    print(f"[i] 本周新星 Top5: {[full for full, _ in agg['stars'][:5]]}")
    print(f"[i] 语言分布: {lang_dist}")


if __name__ == "__main__":
    main()
