#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI & Tech Daily — daily AI/tech news digest generator.

Fetches from free sources (no API keys):
  - Hacker News (official Firebase API) — top stories, AI-filtered
  - arXiv cs.AI (Atom API) — latest papers
  - TechCrunch AI category (RSS)
  - The Verge AI (RSS)

Output: <repo>/ai_daily/digest_YYYY-MM-DD.md  (English markdown, Buttondown-ready)

Usage:
    python fetch_ai_daily.py            # fetch + generate digest, print sample
    python fetch_ai_daily.py --send     # fetch + generate + push to Buttondown
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE, "ai_daily")
ENV_PATH = os.path.join(BASE, ".env")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0"}

AI_KEYWORDS = re.compile(
    r"\b(ai|a\.i\.|llm|gpt|claude|gemini|openai|anthropic|deepseek|mistral|llama|agent|model|"
    r"transformer|neural|machine learning|diffusion|robot|autonomous|chip|semiconductor|nvidia)\b",
    re.I)


def http_get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_hn(limit=15):
    """Top HN stories, keep AI/tech-relevant ones."""
    try:
        items = json.loads(http_get("https://hacker-news.firebaseio.com/v0/topstories.json"))
    except Exception:
        return []
    out = []
    for sid in items[:60]:
        try:
            it = json.loads(http_get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json"))
        except Exception:
            continue
        title = (it or {}).get("title", "")
        if not title or AI_KEYWORDS.search(title) is None:
            continue
        url = it.get("url") or f"https://news.ycombinator.com/item?id={sid}"
        score = it.get("score", 0)
        out.append({"title": title, "url": url, "source": "Hacker News", "score": score})
        if len(out) >= limit:
            break
    return out


def fetch_arxiv(limit=8):
    url = ("http://export.arxiv.org/api/query?search_query=cat:cs.AI&"
           "sortBy=submittedDate&sortOrder=descending&max_results=20")
    try:
        data = http_get(url)
    except Exception:
        return []
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(data)
    out = []
    for e in root.findall("a:entry", ns)[:limit]:
        title = re.sub(r"\s+", " ", e.find("a:title", ns).text or "").strip()
        link = e.find("a:id", ns).text or ""
        out.append({"title": title, "url": link, "source": "arXiv cs.AI"})
    return out


def fetch_rss(url, source, limit=8):
    try:
        data = http_get(url)
    except Exception:
        return []
    ns = {"rss": ""}
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return []
    out = []
    # RSS 2.0: channel/item ; Atom: feed/entry
    for item in root.iter("item") if root.tag.endswith("rss") else root.iter("{http://www.w3.org/2005/Atom}entry"):
        if root.tag.endswith("rss"):
            title = (item.findtext("title") or "").strip()
            link = item.findtext("link") or ""
        else:
            title = (item.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
            link = (item.findtext("{http://www.w3.org/2005/Atom}id") or "")
        if title:
            out.append({"title": title, "url": link, "source": source})
        if len(out) >= limit:
            break
    return out


def render_digest(hn, arxiv, tc, verge, date):
    L = []
    L.append(f"# AI & Tech Daily · {date}")
    L.append("")
    L.append("The most important AI and tech developments in the last 24 hours — curated from "
             "Hacker News, arXiv, and major tech press. Read in under 5 minutes.")
    L.append("")
    L.append("---")
    L.append("")
    if hn:
        L.append("## 🔥 Top AI Stories (Hacker News)")
        L.append("")
        for i, s in enumerate(hn, 1):
            L.append(f"{i}. [{s['title']}]({s['url']}) — HN score {s.get('score', '-')}")
        L.append("")
    if arxiv:
        L.append("## 📄 Latest Papers (arXiv cs.AI)")
        L.append("")
        for i, p in enumerate(arxiv, 1):
            L.append(f"{i}. [{p['title']}]({p['url']})")
        L.append("")
    if tc:
        L.append("## 🗞 TechCrunch · AI")
        L.append("")
        for i, s in enumerate(tc, 1):
            L.append(f"{i}. [{s['title']}]({s['url']})")
        L.append("")
    if verge:
        L.append("## 🗞 The Verge · AI")
        L.append("")
        for i, s in enumerate(verge, 1):
            L.append(f"{i}. [{s['title']}]({s['url']})")
        L.append("")
    L.append("---")
    L.append("")
    L.append("### 🛠 About")
    L.append("")
    L.append("This briefing is generated automatically by an open-source pipeline that aggregates "
             "public sources — no human in the loop. Questions or feedback? Reply to this email.")
    L.append("")
    L.append(f"*Generated: {date} · Sources: Hacker News API, arXiv API, TechCrunch RSS, The Verge RSS*")
    return "\n".join(L)


def push_buttondown(subject, body, send=False):
    key = ""
    if os.path.exists(ENV_PATH):
        for line in open(ENV_PATH, encoding="utf-8"):
            s = line.strip()
            if s.startswith("BUTTONDOWN_API_KEY="):
                key = s.split("=", 1)[1].strip()
    if not key:
        print("[FAIL] BUTTONDOWN_API_KEY not found in .env")
        return 1
    payload = {"subject": subject, "body": body,
               "status": "about_to_send" if send else "draft"}
    req = urllib.request.Request("https://api.buttondown.com/v1/emails", method="POST")
    req.add_header("Authorization", "Token " + key)
    req.add_header("Content-Type", "application/json")
    if send:
        req.add_header("X-Buttondown-Live-Dangerously", "true")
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
    os.makedirs(OUT_DIR, exist_ok=True)
    today = datetime.date.today()

    print("[i] fetching Hacker News ...")
    hn = fetch_hn()
    print(f"[i]   {len(hn)} AI-relevant stories")
    print("[i] fetching arXiv cs.AI ...")
    arxiv = fetch_arxiv()
    print(f"[i]   {len(arxiv)} papers")
    print("[i] fetching TechCrunch AI RSS ...")
    tc = fetch_rss("https://techcrunch.com/category/artificial-intelligence/feed/", "TechCrunch")
    print(f"[i]   {len(tc)} items")
    print("[i] fetching The Verge AI RSS ...")
    verge = fetch_rss("https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "The Verge")
    print(f"[i]   {len(verge)} items")

    date_str = today.strftime("%Y-%m-%d")
    md = render_digest(hn, arxiv, tc, verge, date_str)

    out_path = os.path.join(OUT_DIR, f"digest_{date_str}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"[OK] {out_path}")

    subject = f"AI & Tech Daily — {today.strftime('%b %d, %Y')}"
    rc = push_buttondown(subject, md, send=send)
    return rc


if __name__ == "__main__":
    sys.exit(main())
