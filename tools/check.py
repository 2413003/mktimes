#!/usr/bin/env python3
"""Check stories and pages before publishing: python3 tools/check.py [slug ...]

Reads the stories named (or today's), tries their links, builds the site, then opens the front page, those stories and
their sections in Chrome at phone and computer width. Prints what to fix, and saves pictures in /tmp/mktimes-check/.
"""
import datetime as dt
import functools
import http.server
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import build  # noqa: E402
import leads  # noqa: E402

SHOTS = pathlib.Path("/tmp/mktimes-check")
HYPE = re.compile(r"\b(landmark|exciting|excited to announce|delighted to|vibrant|bustling|iconic|nestled|state-of-the-art|world-class|"
                  r"game-?chang\w+|cutting-edge|delve|testament to|in a bid to|slated|amid|set to transform|boasts?|must-see|hidden gem)\b", re.I)


NO_SCRIPTS = ("mkfm.com", "bbc.co.uk", "bbc.com", "mkdons.com")  # sites that turn scripts away


def words(s):
    return len(re.sub(r"\]\([^)]*\)", "]", s).split())


def source(a):
    return next((ROOT / "content" / "news").glob(f"????-??-??-{a['slug']}.md")).read_text(encoding="utf-8").split("\n---\n", 1)[1].strip()


def read(a, stories):
    """What a story breaks of the rules in GUIDE.md that a script can see."""
    src = source(a)
    paras = [p for p in re.split(r"\n\s*\n", src) if p.strip()]
    text = re.sub(r"\]\([^)]*\)", "]", src)
    quotes = re.findall(r"[\"“]([^\"”]{12,})[\"”]", text)
    outside = re.sub(r"[\"“][^\"”]+[\"”]", "", text)
    others = [x for x in stories if x is not a]
    bad = []
    say = lambda test, msg: bad.append(msg) if test else None
    say(len(a["title"]) > 65, f"headline has {len(a['title'])} characters (65 at most)")
    say(not 8 <= words(a["summary"]) <= 20, f"summary has {words(a['summary'])} words (8 to 20)")
    say(len(a["label"].split()) > 3, "label is longer than three words")
    say(not 100 <= words(src) <= 380, f"story has {words(src)} words (100 to 380)")
    say(any(words(p) > 55 for p in paras if not p.startswith("- ")), "a paragraph is longer than 55 words")
    say(not re.search(r"\]\(https?://", src), "no link to a source in the text")
    say(any(words(q) > 25 for q in quotes), "a quotation is longer than 25 words")
    say(len(a["sources"].split()) < 1, "no sources")
    say(HYPE.search(outside), f"press-release words: {', '.join(sorted({m.group(0) for m in HYPE.finditer(outside)}))}")
    say(" — " in text or "—" in text or " – " in text, "a dash used as punctuation: use a comma, a full stop or brackets")
    say(not a["caption"].rstrip().endswith((".", "?")), "caption needs a full stop")
    say(any(x["photo"] == a["photo"] and abs((a["dt"] - x["dt"]).days) < 60 for x in others), "photo already used in the past 60 days")
    say(a["dt"] > build.NOW + dt.timedelta(minutes=10), "date is in the future")
    for link in re.findall(r"\]\((?!https?://)([^)]+)\)", src):
        say(not any(x["slug"] == link for x in stories), f"link to a story that doesn't exist: {link}")
    return bad


def links(picked):
    """The links that are dead, and the ones a script can't open."""
    found = {url: a["slug"] for a in picked for url in re.findall(r"\]\((https?://[^)\s]+)\)", source(a))}

    def try_it(url):
        host = urllib.parse.urlsplit(url).hostname
        if any(host == h or host.endswith("." + h) for h in NO_SCRIPTS):
            return "unsure"
        try:
            title = re.search(r"<title[^>]*>(.*?)</title>", leads.fetch(url), re.S | re.I)
            return "dead" if title and re.search(r"not found|access denied|\b404\b", title.group(1), re.I) else "fine"
        except urllib.error.HTTPError as e:
            return "dead" if e.code in (404, 410) else "unsure"
        except Exception:
            return "unsure"

    with ThreadPoolExecutor(6) as pool:
        result = dict(zip(found, pool.map(try_it, found)))
    return ([f"{found[u]}: dead link: {u}" for u, r in result.items() if r == "dead"], [u for u, r in result.items() if r == "unsure"])


class Pages(http.server.SimpleHTTPRequestHandler):
    """Serves the folder as GitHub Pages does: /news/slug shows news/slug.html."""
    def translate_path(self, path):
        f = pathlib.Path(super().translate_path(path))
        return str(f if f.exists() else f.with_name(f.name + ".html"))

    def log_message(self, *args):
        pass


def look(paths):
    from playwright.sync_api import sync_playwright
    shutil.rmtree(SHOTS, ignore_errors=True)
    SHOTS.mkdir(parents=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Pages, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base, bad = f"http://127.0.0.1:{server.server_port}/", []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for size, w, h in (("phone", 390, 844), ("computer", 1280, 900)):
            page = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 700 else 1,
                                       is_mobile=w < 700, has_touch=w < 700, reduced_motion="reduce").new_page()
            page.on("pageerror", lambda e: bad.append(f"{size}: script error: {e}"))
            page.on("response", lambda r: r.status >= 400 and bad.append(f"{size}: {r.status} for {r.url.replace(base, '')}"))
            for path in paths:
                page.goto(base + path, wait_until="load")
                for img in page.locator("main img").all():
                    img.scroll_into_view_if_needed()
                page.evaluate("scrollTo(0, 0)")
                page.wait_for_function("[...document.images].every(i => i.complete)")
                for test, msg in (("document.documentElement.scrollWidth > innerWidth", "scrolls sideways"),
                                  ("[...document.images].some(i => !i.naturalWidth)", "a photo doesn't load"),
                                  ("!document.querySelector('h1')", "no headline")):
                    if page.evaluate(test):
                        bad.append(f"{size}: /{path}: {msg}")
                page.screenshot(path=SHOTS / f"{size}-{path.strip('/').replace('/', '-') or 'front'}.png", full_page=path != "" or w < 700)
        browser.close()
    server.shutdown()
    return bad


def domain():
    """Take the site's own address once it points at GitHub Pages. Before that, a CNAME file would only break the site."""
    host, cname = urllib.parse.urlsplit(build.SITE_URL).hostname, ROOT / "CNAME"
    try:
        points_here = set(socket.gethostbyname_ex(host)[2]) <= {f"185.199.{n}.153" for n in (108, 109, 110, 111)}
    except OSError:
        return
    if points_here and not cname.exists():
        cname.write_text(host + "\n")
        print(f"{host} now points at GitHub Pages, so CNAME was added. Commit it with the stories.")


def main():
    stories = build.load()
    today = build.NOW.astimezone(build.LONDON).date()
    picked = [a for a in stories if (a["slug"] in sys.argv[1:] if len(sys.argv) > 1 else a["dt"].astimezone(build.LONDON).date() == today)]
    if not picked:
        raise SystemExit("No such story." if len(sys.argv) > 1 else "No story is dated today.")
    bad = [f"{a['slug']}: {b}" for a in picked for b in read(a, stories)]
    dead, unsure = links(picked)
    bad += dead
    domain()
    subprocess.run([sys.executable, "-B", str(ROOT / "build.py")], check=True)
    bad += look(["", *dict.fromkeys(f"{a['section']}/" for a in picked), *(a["path"] for a in picked)])
    print("\n".join(["Fix these:", *sorted(set(bad))]) if bad else f"All good: {len(picked)} stories checked.")
    if unsure:
        print("A script can't try these links. Make sure you opened each one:", *unsure, sep="\n  ")
    print(f"Pictures to look at: {SHOTS}/")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
