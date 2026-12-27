#!/usr/bin/env python3
"""Start the day here: python3 tools/leads.py [days of news to look back, 4 unless given]

Prints the stories published lately, what is in the diary, and what local organisations have announced.
A * means a story has already used that address. Most stories come from searching; see GUIDE.md.
"""
import datetime as dt
import email.utils
import gzip
import html
import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
NOW = dt.datetime.now(dt.timezone.utc)
LONDON = ZoneInfo("Europe/London")
# Only organisations' own news, from sites that let scripts read them. Never add another newsroom or mkdons.com.
FEEDS = {
    "Council's development company (MKDP)": "https://mkdp.org.uk/feed/",
    "MK Gallery": "https://mkgallery.org/feed/",
    "Fire service": "https://www.bucksfire.gov.uk/feed/",
    "Willen Hospice": "https://www.willen-hospice.org.uk/feed/",
    "Bletchley Park": "https://bletchleypark.org.uk/feed/",
}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "MKTimes/1.0 (https://mktimes.co.uk; news desk)", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
        return (gzip.decompress(data) if r.headers.get("Content-Encoding") == "gzip" else data).decode("utf-8", "replace")


def plain(s):
    s = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", s or "", flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(s)))).strip()


def when(s):
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s[:4].isdigit() else email.utils.parsedate_to_datetime(s)
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except (ValueError, TypeError):
        return None


def feed(url):
    out = []
    for item in re.findall(r"<item[\s>].*?</item>", fetch(url), re.S):
        tag = lambda t: plain(m.group(1)) if (m := re.search(rf"<{t}[^>]*>(.*?)</{t}>", item, re.S)) else ""
        out.append((when(tag("pubDate")), tag("title"), tag("link")))
    return out


def council(_):
    base, out = "https://www.milton-keynes.gov.uk", []
    links = list(dict.fromkeys(re.findall(r'href="(/news/20\d\d/[^"]+)"', fetch(base + "/news"))))[:10]
    with ThreadPoolExecutor(4) as pool:
        for link, page in zip(links, pool.map(lambda x: fetch(base + x), links)):
            title = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
            date = re.search(r"Published:\s*(\d{1,2} \w+ 20\d\d)", plain(page))
            d = dt.datetime.strptime(date.group(1), "%d %B %Y").replace(tzinfo=dt.timezone.utc) if date else None
            out.append((d, plain(title.group(1)) if title else link, base + link))
    return out


def parliament(_):
    q = urllib.parse.urlencode({"searchTerm": "Milton Keynes", "take": 40, "tabledWhenFrom": (NOW - dt.timedelta(days=45)).date().isoformat()})
    rows = json.loads(fetch("https://questions-statements-api.parliament.uk/api/writtenquestions/questions?" + q))["results"]
    out = []
    for v in (r["value"] for r in rows):
        text = plain(v.get("questionText"))
        if "Milton Keynes" in text + (v.get("answerText") or "") and v.get("dateAnswered"):
            out.append((when(v["dateAnswered"]), f"{v['heading']}: {text[:150]}",
                        f"https://questions-statements.parliament.uk/written-questions/detail/{v['dateTabled'][:10]}/{v['uin']}"))
    return out


def published(days=14):
    rows = []
    for f in (ROOT / "content" / "news").glob("*.md"):
        text = f.read_text(encoding="utf-8")
        a = {k: v for k in ("date", "section", "format", "title", "theme") if (v := (re.search(rf"^{k}: (.+)$", text, re.M) or [None, ""])[1])}
        if NOW - when(a["date"]) < dt.timedelta(days=days):
            rows.append(a)
    out = [a for a in rows if (d := when(a["date"]).astimezone(LONDON)).date() == NOW.astimezone(LONDON).date() and d.hour >= 3]
    if out:
        print("STOP: this morning's stories are already out.\n")
    print(f"## Published in the past {days} days: {len(rows)}")
    for a in sorted(rows, key=lambda a: a["date"], reverse=True):
        print(f"  {a['date'][:10]} {a['section']:9} {a.get('format', ''):9} {a['title']} ({a.get('theme', '')})")


def diary(days=10):
    """Dated lines due by then, and the ideas that have no date."""
    text = (ROOT / "content" / "diary.md").read_text(encoding="utf-8")
    last = (NOW + dt.timedelta(days=days)).date().isoformat()
    rows = [r for r in re.findall(r"^- (.+)$", text, re.M) if not re.match(r"\d{4}-\d\d-\d\d", r) or r[:10] <= last]
    print(f"\n## In the diary, to {last}, then ideas: {len(rows)}")
    print("\n".join(f"  {r}" for r in rows))


def main():
    days = float(sys.argv[1]) if len(sys.argv) > 1 else 4
    published()
    diary()
    seen = " ".join(f.read_text(encoding="utf-8") for f in (ROOT / "content" / "news").glob("*.md"))
    jobs = {"City council": (council, None), "Answers in Parliament": (parliament, None), **{k: (feed, u) for k, u in FEEDS.items()}}
    with ThreadPoolExecutor(6) as pool:
        runs = {k: pool.submit(f, u) for k, (f, u) in jobs.items()}
    for name, run in runs.items():
        try:
            rows = [r for r in run.result() if r[0] is None or NOW - r[0] < dt.timedelta(days=days)]
        except Exception as e:  # one source being down mustn't stop the rest
            print(f"\n## {name}: couldn't be read ({type(e).__name__})")
            continue
        print(f"\n## {name}: {len(rows) or 'nothing new'}")
        for d, title, link in sorted(rows, key=lambda r: r[0] or NOW, reverse=True):
            print(f"{'*' if link and link in seen else ' '} {f'{d:%a} {d.day} {d:%b}' if d else '?':11} {title[:170]}\n    {link}")


if __name__ == "__main__":
    main()
