#!/usr/bin/env python3
"""Add an image, gif, or interactive HTML piece to the site.

Usage:
  python3 add_project.py path/to/image.gif --title "Untitled" --date 2026 --medium "Oil on canvas"
  python3 add_project.py path/to/piece.html --title "Untitled" --frame 1200x675

Creates:
  assets/images/<file>   the original image (copied in unless already in the repo)
  assets/works/<file>    the original HTML piece (same)
  assets/thumbs/<slug>   a downscaled WebP thumbnail (gifs stay animated; HTML pieces
                         are screenshotted with headless Chrome, or use --thumbnail)
  view/<slug>.html       a viewer page with the large image/piece and its metadata
and adds a thumbnail linking to the viewer page to index.html.
Only the metadata fields you pass are shown. Requires Pillow (and rsvg-convert
for SVG thumbnails).
"""
import argparse
import html
import re
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path

from PIL import Image, ImageSequence

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "index.html"
IMAGES = ROOT / "assets" / "images"
THUMBS = ROOT / "assets" / "thumbs"
WORKS = ROOT / "assets" / "works"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
VIEWS = ROOT / "view"
MARKER = "<!-- projects:start -->"
THUMB_SIZE = (600, 600)
FIELDS = ["title", "subtitle", "date", "place", "type", "dimensions",
          "medium", "source", "link", "notes"]

VIEW_TEMPLATE = """<!doctype html>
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
    .project {{ display: flex; align-items: flex-end; gap: 16px; margin: 16px; }}
    .project img {{ display: block; max-width: min(75vw, 1200px); max-height: 85vh; height: auto; width: auto; }}
    .project iframe {{ display: block; border: 0; width: min(75vw, 1200px, calc(85vh * {ratio})); aspect-ratio: {ratio}; }}
    .meta {{ color: #888; font-size: 12px; line-height: 1.5; }}
    .meta a {{ color: inherit; }}
    @media (max-width: 600px) {{
      .project {{ flex-direction: column; align-items: flex-start; }}
      .project img, .project iframe {{ max-width: 100%; width: 100%; }}
    }}
  </style>
</head>
<body>
  <a class="back" href="../">&larr; back</a>
  <figure class="project">
    {media}
{caption}  </figure>
</body>
</html>
"""


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "item"


def thumb_suffix(src):
    """Animated GIFs keep their format; everything else becomes a small WebP."""
    return ".gif" if Path(src).suffix.lower() == ".gif" else ".webp"


def make_thumbnail(src, dest):
    if Path(src).suffix.lower() == ".svg":
        if not shutil.which("rsvg-convert"):
            sys.exit("error: SVG thumbnails need rsvg-convert (brew install librsvg), "
                     "or pass --thumbnail with a raster image")
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "svg.png"
            subprocess.run(["rsvg-convert", "--unlimited", "--keep-aspect-ratio",
                            "-w", str(THUMB_SIZE[0]), "-h", str(THUMB_SIZE[1]),
                            "-o", str(png), str(src)], check=True)
            make_thumbnail(png, dest)
        return
    with Image.open(src) as im:
        if getattr(im, "is_animated", False):
            frames, durations = [], []
            for frame in ImageSequence.Iterator(im):
                f = frame.convert("RGBA")
                f.thumbnail(THUMB_SIZE)
                frames.append(f)
                durations.append(frame.info.get("duration", 100))
            frames[0].save(dest, save_all=True, append_images=frames[1:],
                           duration=durations, loop=im.info.get("loop", 0),
                           disposal=2, optimize=True)
        else:
            im.thumbnail(THUMB_SIZE)
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
            im.save(dest, quality=82, method=6)


def screenshot(page, dest, width, height, at):
    """Capture an HTML piece with headless Chrome. ?at=SECONDS lets pieces fast-forward."""
    with tempfile.TemporaryDirectory() as tmp:
        shot = Path(tmp) / "shot.png"
        subprocess.run([CHROME, "--headless=new", "--hide-scrollbars",
                        f"--window-size={width},{height}", "--virtual-time-budget=3000",
                        f"--screenshot={shot}", f"{page.as_uri()}?at={at}"],
                       check=True, capture_output=True, timeout=60)
        # Pad to a square with the piece's own background so the grid's
        # square tiles show the whole frame instead of cropping it.
        with Image.open(shot) as im:
            im = im.convert("RGB")
            side = max(im.size)
            square = Image.new("RGB", (side, side), im.getpixel((0, 0)))
            square.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
            square.save(shot)
        make_thumbnail(shot, dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", help="path to an image or gif")
    for field in FIELDS:
        parser.add_argument(f"--{field}")
    parser.add_argument("--thumbnail", help="image to use as the thumbnail instead of generating one")
    parser.add_argument("--frame", default="1200x675",
                        help="HTML pieces: viewport size WxH for the screenshot and viewer (default 1200x675)")
    parser.add_argument("--at", default="12",
                        help="HTML pieces: seconds into the piece to screenshot (default 12)")
    args = parser.parse_args()
    fw, fh = (int(v) for v in args.frame.lower().split("x"))

    src = Path(args.image).expanduser().resolve()
    if not src.is_file():
        sys.exit(f"error: no such file: {args.image}")
    page = INDEX.read_text(encoding="utf-8")
    if MARKER not in page:
        sys.exit(f"error: couldn't find {MARKER} in index.html")

    # Pick a unique slug for the viewer page.
    base = slugify(args.title or src.stem)
    slug, n = base, 2
    while (VIEWS / f"{slug}.html").exists():
        slug, n = f"{base}-{n}", n + 1

    is_html = src.suffix.lower() in (".html", ".htm")

    # Copy the original into the repo if it isn't there already.
    if ROOT in src.parents:
        image = src
    else:
        folder = WORKS if is_html else IMAGES
        folder.mkdir(parents=True, exist_ok=True)
        image = folder / src.name
        if image.exists():
            sys.exit(f"error: {image.relative_to(ROOT)} already exists; rename the file")
        shutil.copy2(src, image)

    THUMBS.mkdir(parents=True, exist_ok=True)
    if args.thumbnail:
        tsrc = Path(args.thumbnail).expanduser()
        thumb = THUMBS / f"{slug}{thumb_suffix(tsrc)}"
        make_thumbnail(tsrc, thumb)
    elif is_html:
        thumb = THUMBS / f"{slug}.webp"
        screenshot(image, thumb, fw, fh, args.at)
    else:
        thumb = THUMBS / f"{slug}{thumb_suffix(src)}"
        make_thumbnail(image, thumb)

    # Viewer page with the metadata that was provided.
    rows = []
    for field in FIELDS:
        value = getattr(args, field)
        if not value:
            continue
        text = html.escape(value)
        if field == "link":
            text = f'<a href="{html.escape(value, quote=True)}">{text}</a>'
        rows.append(f'      <div class="meta-{field}">{text}</div>')
    caption = (f'    <figcaption class="meta">\n' + "\n".join(rows) + "\n    </figcaption>\n"
               if rows else "")
    alt = html.escape(args.title or src.stem, quote=True)
    VIEWS.mkdir(exist_ok=True)
    src_attr = html.escape("../" + image.relative_to(ROOT).as_posix(), quote=True)
    if is_html:
        media = f'<iframe src="{src_attr}" title="{alt}"></iframe>'
    else:
        media = f'<img src="{src_attr}" alt="{alt}">'
    (VIEWS / f"{slug}.html").write_text(VIEW_TEMPLATE.format(
        title=html.escape(args.title or src.stem),
        media=media,
        ratio=f"{fw} / {fh}",
        caption=caption,
    ), encoding="utf-8")

    # Thumbnail on the main page.
    # Newest first: insert right after the start marker so it lands leftmost.
    entry = (f'\n    <a class="thumb" href="view/{slug}.html">'
             f'<img src="{html.escape(thumb.relative_to(ROOT).as_posix(), quote=True)}" '
             f'alt="{alt}" loading="lazy"></a>')
    INDEX.write_text(page.replace(MARKER, MARKER + entry, 1), encoding="utf-8")
    print(f"Added view/{slug}.html and its thumbnail to index.html")


if __name__ == "__main__":
    main()
