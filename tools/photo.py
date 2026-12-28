#!/usr/bin/env python3
"""Find a freely licensed photo and add it to a story.

    python3 tools/photo.py find bletchley station     look in the index of Milton Keynes photos (tools/photos.json)
    python3 tools/photo.py search cereal bowl         look on Wikimedia Commons itself, for anything the index lacks
    python3 tools/photo.py category Wheelie bins in England     a Commons category and those just below it, newest first
    python3 tools/photo.py get my-story-slug "File name.jpg" [--x 50] [--y 50] [--zoom 1]

find, search and category print the matches and save a numbered contact sheet to /tmp/mktimes-photos.jpg. Look at it.
get saves the photo for the story, cropped to 3:2 (x and y say which part to keep, 0 to 100), and prints the
lines for the story's front matter. Wikimedia often makes shared addresses wait, so commands can take minutes.
"""
import argparse
import hashlib
import html
import io
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "tools" / "photos.json"
SHEET = "/tmp/mktimes-photos.jpg"
CACHE = pathlib.Path("/tmp/mktimes-cache")  # photos already downloaded in this session
COMMONS = "https://commons.wikimedia.org/w/api.php?"
AGENT = {"User-Agent": "MKTimes/1.0 (https://mktimes.co.uk; news photos)"}
FREE = {"CC0", "Public domain"} | {f"{k} {v}" for k in ("CC BY", "CC BY-SA") for v in ("2.0", "2.5", "3.0", "4.0")}


def fetch(url, minutes=9):
    kept = CACHE / hashlib.md5(url.encode()).hexdigest() if "upload." in url else None
    if kept and kept.exists():
        return kept.read_bytes()
    end = time.time() + minutes * 60
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
                data = r.read()
            if kept:
                CACHE.mkdir(exist_ok=True)
                kept.write_bytes(data)
            return data
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503):
                raise SystemExit(f"{e.code} for {url}")
            wait = float(e.headers.get("retry-after") or 5)
        except OSError:
            wait = 5
        if time.time() + wait > end:
            raise SystemExit("Wikimedia is still refusing. Try again later, or use a photo already in assets/photos/.")
        time.sleep(wait + 1)


def api(**query):
    query.update(action="query", format="json", formatversion=2, prop="imageinfo", iiprop="size|mime|extmetadata",
                 iiextmetadatafilter="LicenseShortName|Artist|ImageDescription|DateTimeOriginal")
    for _ in range(8):
        data = json.loads(fetch(COMMONS + urllib.parse.urlencode(query)))
        if "error" not in data:
            return data.get("query", {}).get("pages", [])
        time.sleep(15)
    raise SystemExit("Wikimedia's search is busy. Try find, or try again later.")


def plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def usable(page):
    """The index entry for a photo, or None if it is not a wide enough, freely licensed JPEG."""
    info = (page.get("imageinfo") or [{}])[0]
    meta = {k: plain(v.get("value")) for k, v in info.get("extmetadata", {}).items()}
    w, h = info.get("width", 0), info.get("height", 1)
    if info.get("mime") != "image/jpeg" or w < 1000 or w < h * 1.15 or meta.get("LicenseShortName") not in FREE:
        return None
    return {"w": w, "h": h, "lic": meta["LicenseShortName"], "by": meta.get("Artist", "")[:90],
            "desc": meta.get("ImageDescription", "")[:260], "date": meta.get("DateTimeOriginal", "")[:10], "cats": []}


def thumb(name, width):
    name = name.replace(" ", "_")
    h = hashlib.md5(name.encode()).hexdigest()
    q = urllib.parse.quote(name)
    return f"https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/{width}px-{q}"


def used():
    """When each photo was last used, from the stories."""
    out = {}
    for f in (ROOT / "content" / "news").glob("*.md"):
        m = re.search(r"^photo:\s*(.+)$", f.read_text(encoding="utf-8"), re.M)
        if m:
            name = m.group(1).strip().replace("_", " ")
            out[name] = max(out.get(name, ""), f.name[:10])
    return out


def show(matches):
    if not matches:
        raise SystemExit("Nothing found. Try other words.")
    seen = used()
    for i, (name, p) in enumerate(matches, 1):
        when = seen.get(name.replace("_", " "))
        print(f"{i}. {name}\n   {p['w']}x{p['h']}, {p['lic']}, {p['by']}, taken {p['date'] or '?'}{f', USED {when}' if when else ''}\n   {p['desc'][:170]}")
    print(flush=True)
    font = ImageFont.load_default(26)
    cells, refused, end = [], [], time.time() + 150
    for i, (name, p) in enumerate(matches, 1):
        try:
            data = fetch(thumb(name, 330), minutes=max(0, end - time.time()) / 60)
        except SystemExit:
            refused.append(f"{i}. {thumb(name, 500)}")
            continue
        im = ImageOps.contain(Image.open(io.BytesIO(data)).convert("RGB"), (330, 240))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 44, 34), fill="black")
        d.text((8, 2), str(i), fill="white", font=font)
        cells.append(im)
    if cells:
        cols = 4
        sheet = Image.new("RGB", (cols * 340, -(-len(cells) // cols) * 250), "#777")
        for i, im in enumerate(cells):
            sheet.paste(im, (i % cols * 340 + 5, i // cols * 250 + 5))
        sheet.save(SHEET, quality=82)
        print(f"Contact sheet: {SHEET}")
    if refused:
        print("Wikimedia made these wait too long. See them in the cloud browser instead:", *refused, sep="\n")


def find(words, n):
    index = json.loads(INDEX.read_text(encoding="utf-8"))
    words = [w.lower() for w in words]
    seen, ranked = used(), []
    for name, p in index.items():
        where = [name.lower(), " ".join(p["cats"]).lower(), p["desc"].lower()]
        score = sum(max((3 - i) * (re.search(rf"\b{re.escape(w)}", t) is not None) for i, t in enumerate(where)) for w in words)
        every = all(any(w in t for t in where) for w in words)
        if every or (len(words) > 2 and score >= 2 * len(words)):
            year = int((re.findall(r"(?:19|20)\d\d", p["date"]) or [2005])[0])
            rank = score + min(max(year - 2008, 0), 18) / 9 + min(p["w"], 2400) / 2400  # newer and bigger first
            ranked.append((name in seen or name.replace("_", " ") in seen, -rank, name))
    show([(r[-1], index[r[-1]]) for r in sorted(ranked, key=str)[:n]] if ranked else [])


def search(words, n):
    pages = api(generator="search", gsrsearch=" ".join(words) + " filetype:bitmap", gsrnamespace=6, gsrlimit=50)
    pages.sort(key=lambda p: p.get("index", 0))
    show([(p["title"][5:], e) for p in pages if (e := usable(p))][:n])


def category(words, n):
    name, found = " ".join(words), {}
    top = "Category:" + name
    below = [p["title"] for p in api(generator="categorymembers", gcmtitle=top, gcmtype="subcat", gcmlimit=50)]
    for c in [top] + below:
        for p in api(generator="categorymembers", gcmtitle=c, gcmtype="file", gcmlimit=50, gcmsort="timestamp", gcmdir="desc"):
            if e := usable(p):
                found[p["title"][5:]] = e
    if not found:
        like = json.loads(fetch(COMMONS + urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2,
                                "list": "allcategories", "acprefix": name, "acmin": 1, "aclimit": 60})))["query"]["allcategories"]
        raise SystemExit("\n   ".join(["Nothing usable there. Categories that start like that:"] + [c["category"] for c in like])
                         if like else "Nothing found. Try other words.")
    year = lambda e: (re.findall(r"(?:19|20)\d\d", e["date"]) or ["2005"])[0]
    show(sorted(found.items(), key=lambda x: (year(x[1]), x[1]["w"]), reverse=True)[:n])


def get(slug, name, x, y, zoom):
    name = name.removeprefix("File:").replace("_", " ")
    index = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}
    p = index.get(name) or next((e for page in api(titles="File:" + name) if (e := usable(page))), None)
    if not p:
        raise SystemExit("That file is missing, too small, or not under a licence the site can use.")
    sizes = [s for s in (1280, 1920, 3840) if s < p["w"]] or [960]  # the sizes Wikimedia makes; it refuses originals
    im = Image.open(io.BytesIO(fetch(thumb(name, next((s for s in sizes if s >= 1500 * zoom), sizes[-1])))))
    im = ImageOps.exif_transpose(im).convert("RGB")
    w = min(im.width, im.height * 1.5) / zoom
    left, top = (im.width - w) * x / 100, (im.height - w / 1.5) * y / 100
    box = (left, top, left + w, top + w / 1.5)
    for width, end, quality in ((1280, "", 80), (640, "-640", 76)):
        out = ROOT / "assets" / "photos" / f"{slug}{end}.jpg"
        out.parent.mkdir(parents=True, exist_ok=True)
        im.resize((width, round(width / 1.5)), Image.LANCZOS, box=box).save(out, quality=quality, progressive=True)
    if (when := used().get(name)):
        print(f"Note: a story of {when} already uses this photo.")
    print(f"Saved assets/photos/{slug}.jpg from a {im.width}x{im.height} copy. Look at it, then put these lines in the story:\n"
          f"photo: {name}\nphoto_alt: (what the picture shows, for someone who can't see it)\ncaption: (what and where)\n"
          f"credit: {p['by'] or 'Unknown'}\nlicense: {p['lic']}\n\nIts description: {p['desc']} (taken {p['date'] or 'date unknown'})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=("find", "search", "category", "get"))
    ap.add_argument("words", nargs="+")
    ap.add_argument("-n", type=int, default=12, help="how many to show")
    ap.add_argument("--x", type=float, default=50)
    ap.add_argument("--y", type=float, default=50)
    ap.add_argument("--zoom", type=float, default=1)
    a = ap.parse_args()
    if a.do == "get":
        if len(a.words) != 2:
            sys.exit('Usage: photo.py get my-story-slug "File name.jpg"')
        get(*a.words, a.x, a.y, a.zoom)
    else:
        {"find": find, "search": search, "category": category}[a.do](a.words, a.n)
