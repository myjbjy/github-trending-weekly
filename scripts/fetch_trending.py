#!/usr/bin/env python3
"""抓取 GitHub Trending 数据，保存为 raw.json（供报告生成使用）。
用法: python fetch_trending.py
输出: <脚本同目录>/raw.json
"""
import urllib.request, re, html, json, time, os, sys

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}

def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")

def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return re.sub(r"\s+", " ", s).strip()

def link_texts(art, path):
    out = []
    for m in re.finditer(r'<a[^>]*href="/[^"]*/' + path + r'"[^>]*>(.*?)</a>', art, re.S):
        t = clean(m.group(1))
        if t:
            out.append(t)
    return out

def parse_trending(page):
    repos = []
    for art in re.split(r'<article', page)[1:]:
        try:
            m = re.search(r'<h2[^>]*>.*?href="/([^"]+)"', art, re.S)
            if not m:
                continue
            full = m.group(1).strip().strip("/")
            owner, _, name = full.partition("/")
            if not name:
                continue
            dm = re.search(r'</h2>\s*<p[^>]*>(.*?)</p>', art, re.S)
            desc = clean(dm.group(1)) if dm else ""
            lm = re.search(r'itemprop="program(?:ming)?Language"[^>]*>([^<]+)<', art)
            lang = clean(lm.group(1)) if lm else ""
            sm = re.search(r'([\d,]+)\s+stars today', art)
            stars_today = sm.group(1).replace(",", "") if sm else ""
            stars_total, forks = "", ""
            for t in link_texts(art, "stargazers"):
                if re.match(r'^[\d,]+$', t) and not stars_total:
                    stars_total = t.replace(",", "")
            for t in link_texts(art, "forks"):
                if re.match(r'^[\d,]+$', t) and not forks:
                    forks = t.replace(",", "")
            repos.append({"owner": owner, "name": name, "full": full,
                          "desc": desc, "lang": lang,
                          "stars_today": stars_today, "stars_total": stars_total, "forks": forks})
        except Exception:
            pass
    return repos

def main():
    targets = [("daily", "https://github.com/trending?since=daily"),
               ("weekly", "https://github.com/trending?since=weekly"),
               ("monthly", "https://github.com/trending?since=monthly")]
    for lang in ["python", "typescript", "javascript", "go", "rust", "java"]:
        targets.append(("lang_" + lang, f"https://github.com/trending/{lang}?since=daily"))

    result = {}
    for key, url in targets:
        try:
            result[key] = parse_trending(fetch(url))
            print(f"[OK] {key}: {len(result[key])} repos", file=sys.stderr)
        except Exception as e:
            result[key] = []
            print(f"[FAIL] {key}: {type(e).__name__}: {e}", file=sys.stderr)
        time.sleep(1)

    # 仓库根 = 脚本目录的上级（raw.json 落到仓库根）
    out_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(out_dir, "raw.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    n = sum(len(v) for v in result.values())
    print(f"saved {out_path} ({n} repos total)")

if __name__ == "__main__":
    main()
