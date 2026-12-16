#!/usr/bin/env python3
"""Add a text post, shown as a clickable dot inside the 3D brain (brain/index.html).

Usage:
  python3 add_post.py path/to/post.txt
  python3 add_post.py path/to/post.txt --title "Some title"

Creates brain/brain_posts/<slug>.html with the date, time, optional title and the text
(blank lines separate paragraphs), and adds the post to brain/posts.js.
Each new post goes one layer deeper into the brain than the last (surface, then
deeper bands, wrapping back to the surface after the deepest), at a random spot
in that layer, kept away from earlier dots where possible.
"""

import argparse
import html
import json
import random
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BRAIN = ROOT / "brain"
POSTS_DIR = BRAIN / "brain_posts"  # not "posts": .gitignore ignores every posts/ folder
POSTS_JS = BRAIN / "posts.js"
LAYERS = BRAIN / "layers.json"
PREFIX = "window.POSTS = "
MIN_GAP = 14  # voxels (~12 mm) between dots, when there is room

PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Urbanist&display=swap" rel="stylesheet">
  <style>
    body {{ margin: 0; background: #fff; color: #000; font-family: 'Urbanist', sans-serif; }}
    .back {{ display: inline-block; margin: 16px; color: #888; font-size: 12px; text-decoration: none; }}
    article {{ margin: 16px; max-width: 640px; }}
    h1 {{ font-size: 20px; font-weight: normal; margin: 0 0 4px; }}
    .meta {{ color: #888; font-size: 12px; margin-bottom: 24px; }}
    p {{ font-size: 16px; line-height: 1.6; margin: 0 0 1em; }}
  </style>
</head>
<body>
  <a class="back" href="../">&larr; brain</a>
  <article>
{heading}    <div class="meta">{when}</div>
{body}
  </article>
</body>
</html>
"""


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def load_posts():
    if not POSTS_JS.exists():
        return []
    text = POSTS_JS.read_text(encoding="utf-8").strip()
    if not text.startswith(PREFIX):
        sys.exit(f"error: {POSTS_JS.relative_to(ROOT)} doesn't start with {PREFIX!r}")
    return json.loads(text[len(PREFIX) :].rstrip(";"))


def pick_spot(layer, posts):
    points = layer["points"]
    taken = [p["p"] for p in posts]
    far = [
        q
        for q in points
        if all(sum((a - b) ** 2 for a, b in zip(q, t)) >= MIN_GAP**2 for t in taken)
    ]
    return random.choice(far or points)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("text", help="path to a text file with the post")
    parser.add_argument("--title", help="optional title")
    args = parser.parse_args()

    src = Path(args.text).expanduser()
    if not src.is_file():
        sys.exit(f"error: no such file: {args.text}")
    text = src.read_text(encoding="utf-8").strip()
    if not text:
        sys.exit(f"error: {args.text} is empty")
    title = (args.title or "").strip()

    layers = json.loads(LAYERS.read_text(encoding="utf-8"))["layers"]
    posts = load_posts()
    now = datetime.now()
    date = f"{now:%B} {now.day}, {now.year}"
    time = now.strftime("%I:%M %p").lstrip("0")

    base = f"{now:%Y-%m-%d-%H%M}" + (f"-{slugify(title)}" if slugify(title) else "")
    slug, n = base, 2
    while (POSTS_DIR / f"{slug}.html").exists():
        slug, n = f"{base}-{n}", n + 1

    layer_index = len(posts) % len(layers)
    spot = pick_spot(layers[layer_index], posts)

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    body = "\n".join(
        "    <p>" + html.escape(p).replace("\n", "<br>\n") + "</p>" for p in paragraphs
    )
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    (POSTS_DIR / f"{slug}.html").write_text(
        PAGE.format(
            title=html.escape(title or date),
            heading=f"    <h1>{html.escape(title)}</h1>\n" if title else "",
            when=f"{date}, {time}",
            body=body,
        ),
        encoding="utf-8",
    )

    posts.append(
        {
            "slug": slug,
            "title": title,
            "date": date,
            "time": time,
            "layer": layer_index,
            "p": spot,
        }
    )
    POSTS_JS.write_text(
        PREFIX + json.dumps(posts, indent=1, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    depth = layers[layer_index]["mm"]
    print(
        f"Added brain/brain_posts/{slug}.html in layer {layer_index + 1} of {len(layers)} "
        f"({depth[0]}-{depth[1]} mm deep)"
    )


if __name__ == "__main__":
    main()
