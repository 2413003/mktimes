#!/usr/bin/env python3
"""Build the MK Times website: python3 build.py

Reads the stories in content/news/*.md and writes the finished pages into this folder, which GitHub Pages
serves as it is. Standard library only. How stories are made is in GUIDE.md.
"""
import datetime as dt
import email.utils
import hashlib
import html
import json
import pathlib
import re
import urllib.parse
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent
NAME = "MK Times"
SITE_URL = "https://mktimes.co.uk"
DESCRIPTION = "Milton Keynes news, every morning."
EMAIL = "news@mktimes.co.uk"  # shown on the About page and under each story, for mistakes; hidden while empty
# In menu order. A section joins the menu, and gets its page, with its first story.
SECTIONS = {"city": "City", "travel": "Travel", "business": "Business", "health": "Health",
            "schools": "Schools", "sport": "Sport", "whats-on": "What’s On"}
HOME_MAX = 45  # stories on the front page; older ones stay in their sections and under All stories
INDEXNOW_KEY = "f9d60d12087234c73e68749be3ca5fc0"  # public by design: proves to search engines that this site sent the notice
ANALYTICS = "GTM-K8W2FW82"  # the Google tag of mktimes.co.uk in Google Analytics (G-CRBC60C7Y0); empty switches analytics off
GOOGLE_KEY = "googlecacbf2e418a5f2d7"  # its page proves to Google Search Console who owns the site: keep it
WEBSUB_HUB = "https://pubsubhubbub.appspot.com/"  # tells feed readers at once that feed.xml has changed
LICENCES = {"CC0": "publicdomain/zero/1.0/", "Public domain": "publicdomain/mark/1.0/",
            **{f"CC BY {v}": f"licenses/by/{v}/" for v in ("2.0", "2.5", "3.0", "4.0")},
            **{f"CC BY-SA {v}": f"licenses/by-sa/{v}/" for v in ("2.0", "2.5", "3.0", "4.0")}}
NEEDED = ("title", "summary", "section", "label", "date", "photo", "photo_alt", "caption", "credit", "license", "sources")
LONDON = ZoneInfo("Europe/London")
NOW = dt.datetime.now(dt.timezone.utc)
VERSION = hashlib.md5(b"".join((ROOT / "assets" / n).read_bytes() for n in ("site.css", "site.js"))).hexdigest()[:8]
HOST = urllib.parse.urlsplit(SITE_URL).hostname
SECURE = f'<script>if(location.protocol=="http:"&&location.hostname=="{HOST}")location.replace("https"+location.href.slice(4))</script>'  # visitors always get the secure site
esc = html.escape


# ---------- stories ----------
def curly(s):
    """Straight quotes and apostrophes, typed in the story files, become curly ones. Addresses in links are left alone."""
    out = []
    for i, part in enumerate(re.split(r"(\]\([^)\s]+\))", s)):
        if not i % 2:
            part = re.sub(r'(^|[\s(\[])"', r"\1“", part).replace('"', "”")
            part = re.sub(r"(^|[\s(\[“])'(?=\S)", r"\1‘", part).replace("'", "’")
        out.append(part)
    return "".join(out)


PHONE = re.compile(r"\b0(?:\d{4} \d{6}|\d{2,4} \d{3,4} \d{3,4})\b")


def inline(s):
    """[Links](address), and phone numbers that call when they are tapped."""
    out = []
    for part in re.split(r"(\[[^\]]+\]\([^)\s]+\))", curly(s)):
        m = re.fullmatch(r"\[([^\]]+)\]\(([^)\s]+)\)", part)
        if m:
            out.append(f'<a href="{esc(m[2])}">{esc(m[1], quote=False)}</a>')
        else:
            out.append(PHONE.sub(lambda n: f'<a href="tel:{n[0].replace(" ", "")}">{n[0].replace(" ", "&nbsp;")}</a>', esc(part, quote=False)))
    return "".join(out)


def markdown(src):
    """Paragraphs, lists that start with a hyphen, and [links](address)."""
    out = []
    for part in re.split(r"\n\s*\n", src.strip()):
        rows = [r.strip() for r in part.splitlines()]
        if all(r.startswith("- ") for r in rows):
            out.append("<ul>" + "".join(f"<li>{inline(r[2:])}</li>" for r in rows) + "</ul>")
        else:
            out.append(f"<p>{inline(' '.join(rows))}</p>")
    return "\n".join(out)


def load():
    stories = []
    for f in sorted((ROOT / "content" / "news").glob("*.md")):
        m = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", f.read_text(encoding="utf-8"), re.S)
        if not m:
            raise SystemExit(f"{f.name}: the front matter is missing")
        a = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in m.group(1).splitlines() if line.strip())}
        lost = [k for k in NEEDED if not a.get(k)]
        if lost:
            raise SystemExit(f"{f.name}: missing {', '.join(lost)}")
        a["slug"] = f.stem[11:]
        a["path"] = f"news/{a['slug']}"
        a["dt"] = dt.datetime.fromisoformat(a["date"])
        a["body"] = markdown(m.group(2))
        for k in ("title", "summary", "label", "photo_alt", "caption", "credit"):
            a[k] = curly(a[k])
        if a["section"] not in SECTIONS:
            raise SystemExit(f"{f.name}: section must be one of {', '.join(SECTIONS)}")
        if a["license"] not in LICENCES:
            raise SystemExit(f"{f.name}: license must be one of {', '.join(LICENCES)}")
        for end in (".jpg", "-640.jpg"):
            if not (ROOT / f"assets/photos/{a['slug']}{end}").exists():
                raise SystemExit(f"{f.name}: no photo. Make it with tools/photo.py get")
        stories.append(a)
    if len({a["slug"] for a in stories}) != len(stories):
        raise SystemExit("Two stories have the same slug")
    return sorted(stories, key=lambda a: a["dt"], reverse=True)


# ---------- pieces ----------
def shot(a, end=".jpg"):
    """Where a story's photo is. The address changes when the photo does, so nobody is shown the old one."""
    path = f"assets/photos/{a['slug']}{end}"
    return f"{path}?v={hashlib.md5((ROOT / path).read_bytes()).hexdigest()[:6]}"


def photo(a, p, sizes, first=False):
    small, large = p + shot(a, "-640.jpg"), p + shot(a)
    load_as = 'fetchpriority="high"' if first else 'loading="lazy"'
    return (f'<div class="ph"><img src="{small}" srcset="{small} 640w, {large} 1280w" sizes="{sizes}" '
            f'width="1280" height="853" alt="{esc(a["photo_alt"])}" {load_as} decoding="async"></div>')


def card(a, p, kind="", tag="h3", first=False, summary=False, dated=False):
    """A story on a list page. kind: lead (the top story), big (photo above on phones) or row (small photo beside)."""
    sizes = {"lead": "(min-width: 1000px) 800px, 100vw", "big": "(min-width: 1000px) 390px, 100vw"}.get(kind, "(min-width: 1000px) 390px, 112px")
    text = f'<p class="sum">{esc(a["summary"])}</p>' if summary else ""
    d = a["dt"].astimezone(LONDON)
    date = f' <time datetime="{d:%Y-%m-%d}">{d.day} {d:%b}</time>' if dated else ""
    return (f'<article class="card {kind}">{photo(a, p, sizes, first)}<div class="tx"><p class="label">{esc(a["label"])}{date}</p>'
            f'<{tag}><a href="{p}{a["path"]}">{esc(a["title"])}</a></{tag}>{text}</div></article>')


def nav(p, live, here):
    links = [(f"{k}/", SECTIONS[k]) for k in live] + [("news/", "All stories"), ("about", "About")]
    return "".join(f'<a href="{p}{href}"{" aria-current=page" if href == here else ""}{" class=m" if href in ("news/", "about") else ""}>{esc(name)}</a>'
                   for href, name in links)


def layout(path, title, desc, body, live, image=None, kind="website", head="", p=None):
    p = "../" * path.count("/") if p is None else p
    url = f"{SITE_URL}/{path}"
    foot = "".join(f'<a href="{p}{k}/">{esc(SECTIONS[k])}</a>' for k in live)
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="max-image-preview:large">
<link rel="canonical" href="{url}">
{SECURE}
<meta property="og:site_name" content="{NAME}">
<meta property="og:locale" content="en_GB">
<meta property="og:type" content="{kind}">
<meta property="og:title" content="{esc(title.removesuffix(" | " + NAME))}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image or SITE_URL + "/assets/share.png"}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0d0d0d" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{p}assets/icon.svg" type="image/svg+xml">
<link rel="icon" href="{p}assets/icon-192.png" sizes="192x192" type="image/png">
<link rel="apple-touch-icon" href="{p}assets/icon-180.png">
<link rel="alternate" type="application/rss+xml" title="{NAME}" href="{p}feed.xml">
<link rel="preload" href="{p}assets/fonts/sora.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{p}assets/site.css?v={VERSION}">
{head}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="mast"><div class="wrap">
<button class="burger" type="button" aria-controls="nav" aria-expanded="false" aria-label="Menu"><svg viewBox="0 0 24 24" aria-hidden="true"><path class="o" d="M4 8h16M4 16h16"/><path class="x" d="M6 6l12 12M18 6L6 18"/></svg></button>
<a class="logo" href="{p or "./"}">{NAME}</a>
<nav class="nav" id="nav" aria-label="Sections">{nav(p, live, path)}</nav>
</div></header>
<main id="main">
{body}
</main>
<footer class="foot"><div class="wrap">
<a class="logo" href="{p or "./"}">{NAME}</a>
<nav aria-label="Footer">{foot}<a href="{p}news/">All stories</a><a href="{p}about">About</a><a href="{p}about#privacy">Privacy</a></nav>
</div></footer>
<script src="{p}assets/site.js?v={VERSION}" data-analytics="{ANALYTICS}"></script>
</body>
</html>
"""


# ---------- pages ----------
def home(stories, live):
    """The newest story leads (or the one with lead: yes), with two beside it. Then a band for each section with three
    or more stories left, and everything else under More. Every story up to HOME_MAX is on the page once. A story with
    until: (a date) leaves the front page after that day."""
    today = f"{NOW.astimezone(LONDON):%Y-%m-%d}"
    shown = [a for a in stories if a.get("until", "9") >= today][:HOME_MAX] or stories[:HOME_MAX]
    lead = next((a for a in shown[:12] if a.get("lead") == "yes"), shown[0])
    rest = [a for a in shown if a is not lead]
    top, rest = rest[:2], rest[2:]
    out = ('<div class="wrap top">' + card(lead, "", "lead", "h2", True, True)
           + "".join(card(a, "", "big", "h2") for a in top) + "</div>\n")
    for key in dict.fromkeys(a["section"] for a in rest):  # the section with the newest story first
        mine = [a for a in rest if a["section"] == key]
        mine = mine[:min(6, len(mine) // 3 * 3)]  # full rows of three
        if mine:
            rest = [a for a in rest if a not in mine]
            out += (f'<section class="wrap band"><h2 class="h"><a href="{key}/">{esc(SECTIONS[key])}</a></h2><div class="grid">'
                    + "".join(card(a, "", "big" if i == 0 else "row") for i, a in enumerate(mine)) + "</div></section>\n")
    if rest:
        out += ('<section class="wrap band more"><h2 class="h"><a href="news/">More stories</a></h2><div class="grid">'
                + "".join(card(a, "", "row") for a in rest) + "</div></section>\n")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "name": NAME, "url": SITE_URL + "/"},
        {"@type": "NewsMediaOrganization", "name": NAME, "url": SITE_URL + "/", "logo": SITE_URL + "/assets/icon-192.png",
         "areaServed": {"@type": "City", "name": "Milton Keynes"}}]}
    return layout("", f"{NAME}: Milton Keynes news", DESCRIPTION, f'<h1 class="sr">Milton Keynes news</h1>\n{out}', live,
                  head=f'<script type="application/ld+json">{json.dumps(ld)}</script>\n')


def listing(path, title, stories, live, desc):
    p = "../" * path.count("/")
    rows = "".join(card(a, p, "big" if i == 0 else "row", "h2", i == 0, True, True) for i, a in enumerate(stories))
    return layout(path, f"{title} | {NAME}", desc, f'<div class="wrap list"><h1>{esc(title)}</h1><div class="rows">{rows}</div></div>', live)


def credit(a):
    page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(a["photo"].replace(" ", "_"))
    return (f'<a href="{page}">{esc(a["credit"])}</a>, '
            f'<a href="https://creativecommons.org/{LICENCES[a["license"]]}">{esc(a["license"])}</a>, cropped')


def story(a, stories, live):
    p, url = "../", f"{SITE_URL}/{a['path']}"
    same = [x for x in stories if x is not a and x["section"] == a["section"]][:2]
    others = (same + [x for x in stories if x is not a and x not in same])[:4]
    image = f"{SITE_URL}/{shot(a)}"
    when = a["dt"].astimezone(LONDON)
    updated = ""
    if a.get("updated"):
        u = dt.datetime.fromisoformat(a["updated"]).astimezone(LONDON)
        updated = f', updated {u.day} {u:%B}'
    mistake = f' <a href="mailto:{EMAIL}?subject={urllib.parse.quote(a["title"])}">Report a mistake</a>' if EMAIL else ""
    ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": a["title"], "description": a["summary"],
          "datePublished": a["dt"].isoformat(), "dateModified": (a.get("updated") or a["dt"].isoformat()), "image": [image],
          "author": {"@type": "Organization", "name": NAME, "url": SITE_URL + "/about"},
          "publisher": {"@type": "Organization", "name": NAME, "logo": {"@type": "ImageObject", "url": SITE_URL + "/assets/icon-192.png"}},
          "articleSection": SECTIONS[a["section"]], "isAccessibleForFree": True, "mainEntityOfPage": url}
    body = f"""<article class="wrap art">
<p class="label"><a href="{p}{a["section"]}/">{esc(SECTIONS[a["section"]])}</a></p>
<h1>{esc(a["title"])}</h1>
<p class="sum">{esc(a["summary"])}</p>
<div class="meta"><time datetime="{a["dt"].isoformat()}">{when.day} {when:%B %Y}{updated}</time><button type="button" class="share" data-share><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V3.5M7.5 8L12 3.5 16.5 8M5 12v7.5h14V12"/></svg><span>Share</span></button></div>
<figure>{photo(a, p, "(min-width: 1000px) 960px, 100vw", True)}
<figcaption>{esc(a["caption"])} <span>Photo: {credit(a)}</span></figcaption></figure>
<div class="body">
{a["body"]}
<p class="note">Written with AI from the sources linked above.{mistake}</p>
</div>
</article>
<section class="wrap band next"><h2 class="h">More stories</h2><div class="grid">{"".join(card(x, p, "row") for x in others)}</div></section>"""
    head = (f'<meta property="article:published_time" content="{a["dt"].isoformat()}">\n<meta property="og:image:width" content="1280">\n'
            f'<meta property="og:image:height" content="853">\n<meta property="og:image:alt" content="{esc(a["photo_alt"])}">\n'
            f'<script type="application/ld+json">{json.dumps(ld).replace("</", chr(60) + chr(92) + "/")}</script>\n')
    return layout(a["path"], f"{a['title']} | {NAME}", a["summary"], body, live, image, "article", head)


PRIVACY = """<p>Google Analytics counts visits and shows us which stories are read, so that we can improve the site. It uses cookies that last up to two years, and tells Google which pages you open, your type of device and your rough location. <a href="https://policies.google.com/technologies/partner-sites">How Google uses this</a></p>
<p>We don’t use it for adverts. <button class="link" type="button" data-switch hidden>Turn off analytics</button></p>""" if ANALYTICS else "<p>This site has no cookies, adverts or tracking.</p>"


def about(live):
    contact = (f'<h2>Mistakes</h2>\n<p>Tell us at <a href="mailto:{EMAIL}">{EMAIL}</a> and we’ll put it right.</p>\n' if EMAIL else "")
    body = f"""<div class="wrap page">
<h1>About</h1>
<p class="big">MK Times is Milton Keynes news, kept short. New stories every morning.</p>
{contact}<h2>Photos</h2>
<p>Photos come from Wikimedia Commons, credited under each one. They show the place or thing, not always on the day.</p>
<h2 id="privacy">Privacy</h2>
{PRIVACY}
</div>"""
    return layout("about", f"About | {NAME}", "What MK Times is and how to report a mistake.", body, live)


def feed(stories):
    items = "".join(f"<item><title>{esc(a['title'])}</title><link>{SITE_URL}/{a['path']}</link><guid>{SITE_URL}/{a['path']}</guid>"
                    f"<pubDate>{email.utils.format_datetime(a['dt'])}</pubDate><category>{esc(SECTIONS[a['section']])}</category>"
                    f"<description>{esc(a['summary'])}</description><media:content url=\"{SITE_URL}/{shot(a)}\" "
                    f"medium=\"image\" type=\"image/jpeg\" width=\"1280\" height=\"853\"/></item>\n" for a in stories[:30])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" '
            f'xmlns:media="http://search.yahoo.com/mrss/"><channel>\n<title>{NAME}</title><link>{SITE_URL}/</link>'
            f"<description>{DESCRIPTION}</description><language>en-gb</language>\n"
            f'<atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>\n<atom:link href="{WEBSUB_HUB}" rel="hub"/>\n{items}</channel></rss>\n')


def sitemap(stories, live):
    newest = lambda group: group[0]["dt"].isoformat()
    rows = ([("", newest(stories)), ("news/", newest(stories))]
            + [(f"{k}/", newest([a for a in stories if a["section"] == k])) for k in live]
            + [(a["path"], a.get("updated") or a["dt"].isoformat()) for a in stories] + [("about", None)])
    urls = "".join(f"<url><loc>{SITE_URL}/{path}</loc>{f'<lastmod>{when}</lastmod>' if when else ''}</url>\n" for path, when in rows)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'


def news_sitemap(stories):
    """The stories of the past two days, in the form Google News asks for."""
    urls = "".join(f"<url><loc>{SITE_URL}/{a['path']}</loc><news:news><news:publication><news:name>{NAME}</news:name><news:language>en</news:language>"
                   f"</news:publication><news:publication_date>{a['dt'].isoformat()}</news:publication_date><news:title>{esc(a['title'])}</news:title></news:news></url>\n"
                   for a in stories if NOW - a["dt"] < dt.timedelta(days=2))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n{urls}</urlset>\n')


def main():
    stories = load()
    live = [k for k in SECTIONS if any(a["section"] == k for a in stories)]
    out = {"index.html": home(stories, live), "about.html": about(live),
           "news/index.html": listing("news/", "All stories", stories, live, "Every story from MK Times, newest first."),
           "404.html": layout("404", f"Page not found | {NAME}", "Page not found.",
                              f'<div class="wrap page"><h1>Page not found</h1><p><a href="{SITE_URL}/">Go to the front page</a></p></div>', live,
                              head='<meta name="robots" content="noindex">\n', p=SITE_URL + "/"),
           "feed.xml": feed(stories), "sitemap.xml": sitemap(stories, live), "news-sitemap.xml": news_sitemap(stories),
           "robots.txt": f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\nSitemap: {SITE_URL}/news-sitemap.xml\n",
           f"{INDEXNOW_KEY}.txt": INDEXNOW_KEY, f"{GOOGLE_KEY}.html": f"google-site-verification: {GOOGLE_KEY}.html"}
    for key in live:
        out[f"{key}/index.html"] = listing(f"{key}/", SECTIONS[key], [a for a in stories if a["section"] == key], live,
                                           f"{SECTIONS[key]} news from Milton Keynes.")
    for a in stories:
        out[a["path"] + ".html"] = story(a, stories, live)
    for path, text in out.items():
        (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / path).write_text(text, encoding="utf-8")
    print(f"Built {len(out)} files from {len(stories)} stories.")


if __name__ == "__main__":
    main()
