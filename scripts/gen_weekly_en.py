#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Trending Weekly — English edition generator + Buttondown publisher.

Reuses the parsing/aggregation logic from gen_weekly.py (same directory).
Outputs an English markdown issue and pushes it to Buttondown as a draft
(default) or sends it directly (--send).

Usage:
    python gen_weekly_en.py          # generate English issue + create Buttondown draft
    python gen_weekly_en.py --send   # generate + actually send the email
    python gen_weekly_en.py --days 7 --send
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_weekly import (BASE, ISSUES_DIR, list_daily_reports, parse_report,
                        aggregate, lang_distribution, fmt_stars)

ENV_PATH = os.path.join(BASE, ".env")
API_URL = "https://api.buttondown.com/v1/emails"


def load_api_key():
    if os.path.exists(ENV_PATH):
        for line in open(ENV_PATH, encoding="utf-8"):
            s = line.strip()
            if s.startswith("BUTTONDOWN_API_KEY="):
                return s.split("=", 1)[1].strip()
    return os.environ.get("BUTTONDOWN_API_KEY", "")


def render_en(meta, stars, weekly, daily_tops, lang_dist):
    L = []
    L.append(f"# GitHub Trending Weekly · {meta['period']}")
    L.append("")
    L.append(f"**Issue:** {meta['issue']} ｜ **Period:** {meta['range']} ｜ **Source:** github.com/trending")
    L.append("")
    if meta["report_days"] < 7:
        L.append(f"> ⚠️ Only {meta['report_days']} day(s) of daily report data available this week — "
                 "the Weekly Stars list below is a partial aggregate and will fill in as data accumulates.")
        L.append("")
    L.append("---")
    L.append("")
    L.append("## 🏆 Weekly Stars (Top 15)")
    L.append("")
    L.append("Projects with **sustained momentum**: weighted by how many days they stayed on the "
             "daily trending board and how high they ranked. One-day viral spikes get filtered out.")
    L.append("")
    L.append("| # | Repository | Days on board | Language | ⭐ Total |")
    L.append("| --- | --- | --- | --- | --- |")
    for i, (full, s) in enumerate(stars[:15], 1):
        lang = next(iter(s["langs"]), "-")
        L.append(f"| {i} | [{full}](https://github.com/{full}) | {s['appear_days']} | {lang} | {fmt_stars(s['total_stars'])} |")
    L.append("")
    L.append("## 🔥 This Week's Hottest (GitHub Weekly · Top 20)")
    L.append("")
    L.append("| # | Repository | Description | Language | ⭐ Total | 🍴 Forks |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for i, r in enumerate(weekly[:20], 1):
        desc = (r.get("desc") or "-").replace("|", "\\|")[:70]
        L.append(f"| {i} | [{r['full']}](https://github.com/{r['full']}) | {desc} | {r.get('lang') or '-'} "
                 f"| {fmt_stars(r.get('stars_total'))} | {r.get('forks') or '-'} |")
    L.append("")
    L.append("## 📊 Language Distribution (Weekly board)")
    L.append("")
    for lang, cnt in lang_dist:
        L.append(f"- {lang}: {cnt}")
    L.append("")
    L.append("## 📅 Daily Leaders")
    L.append("")
    for d, tops in daily_tops:
        if tops:
            L.append(f"- **{d.strftime('%m-%d')}**: {tops[0]['full']}"
                     + (f" — {tops[0]['desc'][:60]}" if tops[0].get("desc") else ""))
    L.append("")
    L.append("---")
    L.append("")
    L.append("### 🛠 About this newsletter")
    L.append("")
    L.append("This digest is produced by a fully automated pipeline: GitHub Trending is scraped daily, "
             "7 days of data are aggregated every Monday, and this issue is generated and sent — no human in the loop. "
             "**The entire pipeline is open source:** https://github.com/myjbjy/github-trending-weekly")
    L.append("")
    L.append("**Weekly Stars** ranks repositories by how many days they appeared on the daily trending board "
             "and how high they ranked — sustained momentum, not one-off virality.")
    L.append("")
    L.append("Questions, feedback, or want your project featured? Just reply to this email.")
    L.append("")
    L.append(f"*Generated: {meta['generated']} · Data: github.com/trending*")
    return "\n".join(L)


def push_buttondown(subject, body, send=False):
    key = load_api_key()
    if not key:
        print("[FAIL] BUTTONDOWN_API_KEY not found in .env")
        return 1
    payload = {"subject": subject, "body": body}
    if not send:
        payload["status"] = "draft"
    req = urllib.request.Request(API_URL, method="POST")
    req.add_header("Authorization", "Token " + key)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data=json.dumps(payload).encode(), timeout=30) as r:
            res = json.loads(r.read().decode())
            mode = "SENT" if send else "draft"
            print(f"[OK] email {res.get('id')} status={res.get('status')} ({mode})")
            return 0
    except urllib.error.HTTPError as e:
        print(f"[FAIL] HTTP {e.code}: {e.read().decode()[:300]}")
        return 1
    except Exception as e:
        print(f"[FAIL] {e}")
        return 1


def main():
    send = "--send" in sys.argv
    days = 7
    if "--days" in sys.argv:
        try:
            days = int(sys.argv[sys.argv.index("--days") + 1])
        except (ValueError, IndexError):
            pass

    today = datetime.date.today()
    iso = today.isocalendar()
    issue = f"{iso[0]}-W{iso[1]:02d}"
    monday = today - datetime.timedelta(days=today.weekday())
    sunday = monday + datetime.timedelta(days=6)
    meta = {
        "issue": issue,
        "period": f"{monday.strftime('%b %d')} – {sunday.strftime('%b %d')}",
        "range": f"{monday.isoformat()} ~ {sunday.isoformat()}",
        "generated": today.isoformat(),
        "report_days": 0,
    }

    reports = list_daily_reports(days)
    meta["report_days"] = len(reports)
    days_data = [(d, parse_report(p)) for d, p in reports]
    agg = aggregate(days_data)

    weekly = []
    raw_path = os.path.join(BASE, "raw.json")
    if os.path.exists(raw_path):
        try:
            with open(raw_path, encoding="utf-8") as f:
                weekly = (json.load(f) or {}).get("weekly") or []
        except Exception:
            pass
    if not weekly:
        for d, rep in reversed(days_data):
            if rep["weekly"]:
                weekly = rep["weekly"]
                break

    lang_dist = lang_distribution(weekly)
    md = render_en(meta, agg["stars"], weekly, agg["daily_tops"], lang_dist)

    out_path = os.path.join(ISSUES_DIR, f"{issue}_GitHub_Trending_Weekly_EN.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"[OK] {out_path}")

    subject = f"GitHub Trending Weekly #{issue} — {meta['period']}"
    rc = push_buttondown(subject, md, send=send)
    print(f"[i] top repos: {[full for full, _ in agg['stars'][:3]]}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
