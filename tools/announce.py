#!/usr/bin/env python3
"""Tell search engines and feed readers about new and changed stories: python3 tools/announce.py BASE (or --all)

.github/workflows/announce.yml runs this whenever a push changes a story. It waits until the pages are live, then
tells IndexNow (Bing, Yandex, Seznam, Naver and Yep; Google reads the sitemaps by itself) and the hub in feed.xml.
It does nothing until the site is up at its own address.
"""
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from build import INDEXNOW_KEY, SITE_URL, WEBSUB_HUB  # noqa: E402


def fetch(url, data=None, kind=None):
    head = {"User-Agent": f"MKTimesAnnounce/1.0 (+{SITE_URL})", **({"Content-Type": kind} if kind else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=head), timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except OSError as e:
        return 0, str(e)


def changed(base):
    names = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AMR", base, "HEAD", "--", "content/news"],
                           cwd=ROOT, check=True, capture_output=True, text=True).stdout.split()
    sections = {re.search(r"^section:\s*(\S+)", (ROOT / n).read_text(encoding="utf-8"), re.M).group(1) for n in names}
    return [f"news/{pathlib.Path(n).stem[11:]}" for n in names] + (["", "news/"] + [f"{s}/" for s in sorted(sections)] if names else [])


def body(page):
    m = re.search(r"<article.*?</article>", page, re.S)
    return m.group(0) if m else None


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    if fetch(f"{SITE_URL}/{INDEXNOW_KEY}.txt")[1].strip() != INDEXNOW_KEY:
        time.sleep(150)  # the first publish may still be on its way
        if fetch(f"{SITE_URL}/{INDEXNOW_KEY}.txt")[1].strip() != INDEXNOW_KEY:
            print(f"The site isn't live at {SITE_URL} yet, so there is nothing to announce.")
            return
    if sys.argv[1] == "--all":
        paths = [u[len(SITE_URL) + 1:] for u in re.findall(r"<loc>(.*?)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))]
    else:
        paths = changed(sys.argv[1])
    if not paths:
        print("No story has changed.")
        return
    waiting, end = [p for p in paths if re.fullmatch(r"news/.+", p)], time.time() + 720
    while waiting:
        waiting = [p for p in waiting if body(fetch(f"{SITE_URL}/{p}?check={int(time.time())}")[1])
                   != body((ROOT / f"{p}.html").read_text(encoding="utf-8"))]
        if waiting and time.time() > end:
            raise SystemExit("Not announced, because these pages aren't live yet: " + ", ".join(waiting))
        if waiting:
            time.sleep(20)
    notice = {"host": urllib.parse.urlsplit(SITE_URL).netloc, "key": INDEXNOW_KEY,
              "keyLocation": f"{SITE_URL}/{INDEXNOW_KEY}.txt", "urlList": [f"{SITE_URL}/{p}" for p in paths]}
    code, _ = fetch("https://api.indexnow.org/indexnow", json.dumps(notice).encode(), "application/json; charset=utf-8")
    hub, _ = fetch(WEBSUB_HUB, urllib.parse.urlencode({"hub.mode": "publish", "hub.url": f"{SITE_URL}/feed.xml"}).encode())
    print(f"Told IndexNow about {len(paths)} addresses ({code}) and the feed hub ({hub}).")


if __name__ == "__main__":
    main()
