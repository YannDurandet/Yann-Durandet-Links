#!/usr/bin/env python3
"""Publish a blog article, or rebuild every blog page from articles/*.md.

  python3 scripts/publish.py text.md art.png [--strip strip.png]   publish a new article
  python3 scripts/publish.py                                       rebuild after editing articles/<slug>.md

See CLAUDE.md for the text format. Publishing needs Pillow (pip install pillow); rebuilding needs only Python 3.9+.
"""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from string import Template
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://yanndurandet.me"
YANN = "https://durandet.studio/#yann"
REQUIRED = ["title", "description", "summary", "summary_fr", "image_alt", "map_credit"]
FIELDS = REQUIRED + ["keywords", "published", "modified"]
# The characters in assets/fonts/plex-*.woff2; anything else shows in the fallback font.
FONT = {chr(c) for c in range(0x20, 0x7F)} | set("\u00a0«»ÀÂÇÈÉÊËÎÏÔÙÛÜàâçèéêëîïôùûüÿŒœ–—‘’“”…")

UNSUPPORTED_LINE = re.compile(r"#(?!# )|[-*+] |\d{1,2}[.)] |>|```|\||!\[|</?[a-zA-Z]|-{3,}$")
INLINE = re.compile(
    r"\\(?P<literal>[!-/:-@\[-`{-~])"
    r"|\[(?P<text>[^\]]+)\]\((?P<url>(?:https?://|mailto:|/)(?:[^\s()\"<>]|\([^\s()\"<>]*\))+)\)"
    r"|\*\*(?=\S)(?P<bold>.+?)(?<=\S)\*\*(?!\*)"
    r"|(?<![\w*])\*(?=[^\s*])(?P<italic>.+?)(?<=\S)\*(?![\w*])"
    r"|(?P<unsupported>!\[|`|~~)"
)


def fail(message):
    sys.exit(f"Nothing was changed. {message}")


def esc(text):
    """Text or a double-quoted attribute value, as HTML."""
    return html.escape(text, quote=False).replace('"', "&quot;").replace("\u00a0", "&nbsp;")


def text_html(text):
    return html.escape(text, quote=False).replace("\u00a0", "&nbsp;")


def json_ld(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


# --- Article sources ---

def parse(path):
    """Read `field: value` lines between two --- lines, then the text."""
    match = re.match(r"---\n(.*?)\n---\n(.*)", path.read_text(encoding="utf-8-sig"), re.S)
    if not match:
        fail(f"{path}: must start with its fields between two --- lines (see CLAUDE.md).")
    article = {}
    for line in filter(str.strip, match[1].split("\n")):
        key, colon, value = line.partition(":")
        if not colon or key not in FIELDS or key in article:
            fail(f"{path}: unknown or repeated field: {line}")
        article[key] = value.strip()
    missing = [key for key in REQUIRED if not article.get(key)]
    if missing:
        fail(f"{path}: missing {', '.join(missing)}.")
    if article["map_credit"] not in ("yes", "no"):
        fail(f"{path}: map_credit must be yes or no.")
    article["body"] = match[2].strip()
    if not article["body"]:
        fail(f"{path}: there is no text.")
    article["html"] = body_html(article["body"], path)
    return article


def serialize(article):
    fields = "".join(f"{key}: {article[key]}\n" for key in FIELDS if article.get(key))
    return f"---\n{fields}---\n\n{article['body']}\n"


def inline_html(text, path):
    out, end = [], 0
    for m in INLINE.finditer(text):
        out.append(text_html(text[end:m.start()]))
        end = m.end()
        if m["unsupported"]:
            fail(f"{path}: the site has no style for {m['unsupported']} yet: {text[:60]}")
        elif m["literal"]:
            out.append(text_html(m["literal"]))
        elif m["url"]:
            out.append(f'<a href="{esc(m["url"])}">{inline_html(m["text"], path)}</a>')
        elif m["bold"]:
            out.append(f"<strong>{inline_html(m['bold'], path)}</strong>")
        else:
            out.append(f"<em>{inline_html(m['italic'], path)}</em>")
    return "".join(out) + text_html(text[end:])


def body_html(body, path):
    """Every non-empty line is a paragraph, or a heading if it starts with ##."""
    out = []
    for line in filter(None, map(str.strip, body.split("\n"))):
        if UNSUPPORTED_LINE.match(line):
            fail(f"{path}: only paragraphs and ## headings have a style on the site: {line[:60]}")
        if line.startswith("## "):
            out.append(f"\n      <h2>{inline_html(line[3:].strip(), path)}</h2>")
        else:
            out.append(f"      <p>{inline_html(line, path)}</p>")
    return "\n".join(out).lstrip("\n")


def slugify(title):
    ascii_title = unicodedata.normalize("NFKD", re.sub("[’']", "", title)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")


# --- Pages ---

def article_page(a):
    url = f"{SITE}/blog/{a['slug']}/"
    image = f"{SITE}/assets/og-{a['slug']}.png"
    published = datetime.fromisoformat(a["published"])
    posting = {
        "@type": "BlogPosting", "@id": f"{url}#article", "url": url, "mainEntityOfPage": url,
        "headline": a["title"], "description": a["description"],
        "datePublished": a["published"], "dateModified": a["modified"], "inLanguage": "en",
        "wordCount": len(html.unescape(re.sub(r"<[^>]+>", "", a["html"])).split()),
    }
    if a.get("keywords"):
        posting["keywords"] = [k.strip() for k in a["keywords"].split(",") if k.strip()]
    posting |= {
        "image": {"@type": "ImageObject", "url": image, "width": 1200, "height": 630},
        "author": {"@type": "Person", "@id": YANN, "name": "Yann Durandet", "url": f"{SITE}/"},
        "publisher": {"@id": YANN},
        "isPartOf": {"@type": "Blog", "@id": f"{SITE}/blog/#blog", "name": "Yann Durandet’s Blog", "url": f"{SITE}/blog/"},
    }
    trail = [("Yann Durandet", f"{SITE}/"), ("Blog", f"{SITE}/blog/"), (a["title"], url)]
    breadcrumb = {
        "@type": "BreadcrumbList", "@id": f"{url}#breadcrumb",
        "itemListElement": [{"@type": "ListItem", "position": i, "name": name, "item": item}
                            for i, (name, item) in enumerate(trail, 1)],
    }
    credit = ('\n    <p class="credit">Map data: <a href="https://www.openstreetmap.org/copyright">'
              "© OpenStreetMap contributors</a></p>") if a["map_credit"] == "yes" else ""
    template = (ROOT / "scripts/article-template.html").read_text(encoding="utf-8")
    return Template(template).substitute(
        slug=a["slug"], url=url, image=image,
        title=text_html(a["title"]), title_attr=esc(a["title"]), description=esc(a["description"]),
        image_alt=esc(a["image_alt"]), published=a["published"], modified=a["modified"],
        date=f"{published:%Y-%m-%d}", date_text=f"{published:%B} {published.day}, {published.year}",
        json_ld=json_ld({"@context": "https://schema.org", "@graph": [posting, breadcrumb]}),
        body=a["html"], credit=credit,
    )


def card(a, french, heading, indent, loading):
    summary = text_html(a["summary_fr"]) + " (en&nbsp;anglais)" if french else text_html(a["summary"])
    lines = [
        f'<a class="card" href="/blog/{a["slug"]}/">',
        f'  <img src="/assets/thumb-{a["slug"]}.webp" width="712" height="96" alt="" {loading} decoding="async">',
        f'  <{heading} lang="en">{text_html(a["title"])}</{heading}>',
        f"  <p>{summary}</p>",
        "</a>",
    ]
    return "\n".join(indent + line for line in lines)


def swap(text, pattern, new, path):
    """Replace the one place that matches, or stop: the page no longer looks the way this script expects."""
    text, count = re.subn(pattern, lambda _: new, text, flags=re.S)
    if count != 1:
        fail(f"{path}: expected one match for {pattern!r}, found {count}.")
    return text


def list_posting(a):
    url = f"{SITE}/blog/{a['slug']}/"
    return {"@type": "BlogPosting", "@id": f"{url}#article", "url": url, "headline": a["title"],
            "datePublished": a["published"], "inLanguage": "en",
            "image": f"{SITE}/assets/og-{a['slug']}.png", "author": {"@id": YANN}}


def feed_item(a):
    url = f"{SITE}/blog/{a['slug']}/"
    xml = lambda text: html.escape(text, quote=False)
    return f"""    <item>
      <title>{xml(a["title"])}</title>
      <link>{url}</link>
      <guid isPermaLink="true">{url}</guid>
      <pubDate>{format_datetime(datetime.fromisoformat(a["published"]))}</pubDate>
      <dc:creator>Yann Durandet</dc:creator>
      <description>{xml(a["description"])}</description>
    </item>"""


def sitemap_entry(a):
    return f"""  <url>
    <loc>{SITE}/blog/{a["slug"]}/</loc>
    <lastmod>{a["modified"]}</lastmod>
    <image:image>
      <image:loc>{SITE}/assets/blog-{a["slug"]}.webp</image:loc>
    </image:image>
  </url>"""


def build(articles, now):
    """Every file that depends on the articles, as {path: new content}."""
    files = {}
    read = lambda path: (ROOT / path).read_text(encoding="utf-8")

    for a in articles:
        path = f"blog/{a['slug']}/index.html"
        files[path] = article_page(a)
        # An edited title or text gets a new modified date.
        if (ROOT / path).exists():
            text = lambda page: re.search(r"<article>.*</article>", page, re.S)[0]
            if text(read(path)) != text(files[path]):
                a["modified"] = now.isoformat()
                files[path] = article_page(a)
        files[f"articles/{a['slug']}.md"] = serialize(a)

    articles = sorted(articles, key=lambda a: datetime.fromisoformat(a["published"]), reverse=True)

    for path, french in (("index.html", False), ("fr/index.html", True)):
        cards = "\n\n".join(card(a, french, "h3", "      ", 'loading="lazy"') for a in articles)
        files[path] = swap(read(path), r'      <a class="card" href="/blog/.*?(?=\n    </section>)', cards, path)

    for path, french in (("blog/index.html", False), ("fr/blog/index.html", True)):
        cards = "\n\n".join(card(a, french, "h2", "    ", 'loading="lazy"' if i else 'fetchpriority="high"')
                            for i, a in enumerate(articles))
        page = swap(read(path), r'    <a class="card" href="/blog/.*?(?=\n\n    <p class="projects">)', cards, path)
        posts = '"blogPost":' + json_ld([list_posting(a) for a in articles])
        files[path] = swap(page, r'"blogPost":\[.*?\](?=\},\{"@type":"WebSite")', posts, path)

    files["feed.xml"] = swap(read("feed.xml"), r"    <item>.*(?=\n  </channel>)",
                             "\n".join(map(feed_item, articles)), "feed.xml")
    files["_redirects"] = swap(read("_redirects"), r"(?:/blog/[^ /]+ /blog/[^ /]+/ 301\n)+",
                               "".join(f"/blog/{a['slug']} /blog/{a['slug']}/ 301\n" for a in articles), "_redirects")

    # Article entries follow the four fixed pages, whose date moves only when the page changes.
    sitemap = swap(read("sitemap.xml"), rf"  <url>\n    <loc>{SITE}/blog/[^<]+</loc>.*(?=\n</urlset>)",
                   "\n".join(map(sitemap_entry, articles)), "sitemap.xml")
    for path in ("index.html", "fr/index.html", "blog/index.html", "fr/blog/index.html"):
        if files[path] != read(path):
            loc = f"<loc>{SITE}/{path.removesuffix('index.html')}</loc>\n    <lastmod>"
            sitemap = swap(sitemap, re.escape(loc) + "[^<]+", f"{loc}{now:%Y-%m-%d}", "sitemap.xml")
    files["sitemap.xml"] = sitemap
    return files


# --- Images ---

def load_image(path, size):
    try:
        from PIL import Image, ImageCms, ImageOps
    except ImportError:
        fail("Publishing needs Pillow: pip install pillow")
    import io
    try:
        image = ImageOps.exif_transpose(Image.open(path))
    except OSError as error:
        fail(f"{path}: {error}")
    if image.size != size:
        fail(f"{path} is {image.width}x{image.height}. Export it at exactly {size[0]}x{size[1]}: "
             "resizing here would blur the dithering.")
    if image.has_transparency_data:
        if image.convert("RGBA").getchannel("A").getextrema()[0] < 255:
            fail(f"{path} has transparent areas. Export it on a solid background.")
        image = image.convert("RGBA")
    icc = image.info.get("icc_profile")
    if icc and image.mode in ("RGB", "CMYK", "L"):
        image = ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                          ImageCms.createProfile("sRGB"), outputMode="RGB")
    image = image.convert("RGB")
    image.info.clear()
    return image


def save_images(slug, art, strip):
    from PIL import ImageChops
    assets = ROOT / "assets"
    for name, image in ((f"blog-{slug}.webp", art), (f"thumb-{slug}.webp", strip)):
        image.save(assets / name, lossless=True, quality=100, method=6)
    # A palette makes a smaller PNG; use one only if it loses nothing.
    og = art
    if art.getcolors(256):
        palette = art.quantize(256, dither=0)
        if not ImageChops.difference(palette.convert("RGB"), art).getbbox():
            og = palette
    og.save(assets / f"og-{slug}.png", optimize=True)
    for name in (f"blog-{slug}.webp", f"thumb-{slug}.webp", f"og-{slug}.png"):
        print(f"  assets/{name} ({(assets / name).stat().st_size // 1024} KB)")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("text", nargs="?", type=Path, help="the article, with its fields")
    parser.add_argument("image", nargs="?", type=Path, help="1200x630 artwork")
    parser.add_argument("--strip", type=Path, help="712x96 card image (default: the middle of the artwork)")
    args = parser.parse_args()
    if args.text and not args.image:
        parser.error("a new article needs its image too")

    now = datetime.now(ZoneInfo("Pacific/Auckland")).replace(microsecond=0)
    articles = []
    for path in sorted((ROOT / "articles").glob("*.md")):
        article = parse(path)
        if not article.get("published") or not article.get("modified"):
            fail(f"{path}: missing its dates. Publish new articles with a text file and an image.")
        articles.append(article | {"slug": path.stem})
    orphans = {p.parent.name for p in (ROOT / "blog").glob("*/index.html")} - {a["slug"] for a in articles}
    if orphans:
        fail(f"No articles/<slug>.md for: {', '.join(sorted(orphans))}.")

    new = None
    if args.text:
        new = parse(args.text)
        new |= {"slug": slugify(new["title"]), "published": now.isoformat(), "modified": now.isoformat()}
        if not new["slug"]:
            fail("The title has no letters or digits to make a URL from.")
        if new["slug"] in {a["slug"] for a in articles}:
            fail(f"/blog/{new['slug']}/ is already published. To change it, edit articles/{new['slug']}.md "
                 "and run this script with no arguments.")
        art = load_image(args.image, (1200, 630))
        strip = load_image(args.strip, (712, 96)) if args.strip else art.crop((244, 267, 956, 363))
        articles.append(new)

    # Work everything out before writing anything, so a failure leaves the site as it was.
    files = build(articles, now)
    if new:
        print(f"Publishing {SITE}/blog/{new['slug']}/")
        save_images(new["slug"], art, strip)
    changed = 0
    for path, content in files.items():
        target = ROOT / path
        if not target.exists() or target.read_text(encoding="utf-8") != content:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            print(f"  {path}")
            changed += 1
    if not changed:
        print("Everything is up to date.")
    for a in articles:
        odd = set(a["title"] + a["summary"] + a["summary_fr"] + a["body"]) - FONT - {"\n", "\t"}
        if odd:
            print(f"Warning: {a['slug']}: not in the site's font, so shown in a fallback: {' '.join(sorted(odd))}")


if __name__ == "__main__":
    main()
