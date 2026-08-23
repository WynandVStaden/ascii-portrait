#!/usr/bin/env python3
"""Turn a photo into ASCII art that still looks like a person.

The naive version of this — map brightness to characters — produces mud on real
photographs. A portrait shot against any kind of textured background gives you
noise, because you are sampling a 4000px image onto an 80-column grid and every
detail finer than one cell aliases into speckle.

Four things fix it, in order of how much they matter:

  1. Blur before downsampling. Counterintuitive, but you are discarding 99.9% of
     the pixels; detail finer than one output cell can only become noise.
  2. A vignette. Poor man's background removal — fade the edges to black and the
     subject is the only thing left holding contrast. No segmentation model.
  3. Aspect correction. Character cells are ~2x taller than wide. Skip this and
     faces come out stretched and ghoulish.
  4. Asymmetric autocontrast. Bright backgrounds (sky, sunlit walls) squash the
     subject into the middle of the range; clip harder at the top than the bottom.

Usage:
    python ascii_portrait.py photo.jpg
    python ascii_portrait.py photo.jpg --width 100 --invert
    python ascii_portrait.py photo.jpg --crop 738,1250,2488,3350 --preview out.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
except ImportError:
    sys.exit("Pillow is required:  pip install pillow")

# Characters ordered by visual density. This is the whole palette — ten shades
# of grey made of punctuation.
RAMP = " .:-=+*#%@"

# A character cell is roughly twice as tall as it is wide. Tune per font:
# ~0.5 for most terminals, ~0.45 for GitHub's monospace stack.
DEFAULT_ASPECT = 0.47


def center_crop(im: Image.Image, aspect: float, zoom: float = 1.0) -> Image.Image:
    """Crop to a target width/height ratio, keeping the middle.

    Biased slightly above centre — in a portrait the face sits above the
    midpoint, and cropping to true centre tends to cut the forehead.

    `zoom` > 1 tightens the crop around that point. There is no face detection
    here, so a subject that is small in frame needs either --zoom or an explicit
    --crop; nothing can infer where the face is from brightness alone.
    """
    w, h = im.size
    target_h = w / aspect
    if target_h <= h:
        top = max(0, int((h - target_h) * 0.35))
        im = im.crop((0, top, w, min(h, top + int(target_h))))
    else:
        target_w = h * aspect
        left = int((w - target_w) / 2)
        im = im.crop((left, 0, left + int(target_w), h))

    if zoom > 1.0:
        w, h = im.size
        nw, nh = int(w / zoom), int(h / zoom)
        left = (w - nw) // 2
        top = int((h - nh) * 0.35)      # same upward bias
        im = im.crop((left, top, left + nw, top + nh))
    return im


def apply_vignette(im: Image.Image, strength: float = 0.13) -> Image.Image:
    """Multiply by a soft elliptical mask so the background falls away."""
    w, h = im.size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    cx, cy = w * 0.52, h * 0.46          # slightly above centre: the face, not the chest
    rx, ry = w * 0.52, h * 0.52
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(w * strength))
    return Image.composite(im, Image.new("L", (w, h), 0), mask)


def prepare(path: Path, crop=None, aspect_crop=None, zoom=1.0, blur=2.2,
            contrast=1.25, vignette=True, cutoff=(1, 12)) -> Image.Image:
    im = Image.open(path).convert("L")

    if crop:
        im = im.crop(crop)
    elif aspect_crop:
        im = center_crop(im, aspect_crop, zoom)

    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    im = ImageOps.autocontrast(im, cutoff=cutoff)
    if contrast != 1.0:
        im = ImageEnhance.Contrast(im).enhance(contrast)
    if vignette:
        im = apply_vignette(im)
    return im


def to_ascii(im: Image.Image, width: int, ramp: str = RAMP,
             aspect: float = DEFAULT_ASPECT) -> list[str]:
    w0, h0 = im.size
    height = max(1, int(width * (h0 / w0) * aspect))
    small = im.resize((width, height), Image.LANCZOS)

    px = small.load()
    n = len(ramp) - 1
    rows = []
    for y in range(height):
        # +0.5 rounds instead of truncating; truncation biases the whole
        # image one shade dark, which is very visible on faces.
        row = "".join(ramp[min(n, int((px[x, y] / 255) * n + 0.5))] for x in range(width))
        rows.append(row.rstrip())
    return rows


def parse_crop(value: str) -> tuple[int, int, int, int]:
    parts = [int(p) for p in value.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("--crop needs 4 values: left,top,right,bottom")
    return tuple(parts)


def main() -> int:
    p = argparse.ArgumentParser(
        description="Convert a photo to ASCII art.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Tip: run with --preview to see the processed greyscale image. "
               "Iterating on that is far faster than squinting at ASCII.")
    p.add_argument("image", type=Path)
    p.add_argument("--width", type=int, default=72, help="output columns (default 72)")
    p.add_argument("--crop", type=parse_crop, metavar="L,T,R,B",
                   help="explicit crop box in source pixels")
    p.add_argument("--aspect-crop", type=float, default=0.83, metavar="RATIO",
                   help="auto center-crop to this width/height ratio (default 0.83)")
    p.add_argument("--zoom", type=float, default=1.0, metavar="N",
                   help="tighten the auto-crop by this factor, e.g. 2.0 for a head-and-shoulders "
                        "shot from a full-body photo")
    p.add_argument("--aspect", type=float, default=DEFAULT_ASPECT,
                   help="character cell width/height (default 0.47)")
    p.add_argument("--blur", type=float, default=2.2, help="pre-downsample blur radius")
    p.add_argument("--contrast", type=float, default=1.25)
    p.add_argument("--no-vignette", action="store_true",
                   help="keep the background (useful for landscapes, bad for portraits)")
    p.add_argument("--invert", action="store_true",
                   help="dense characters for dark areas — correct on LIGHT backgrounds. "
                        "The default suits dark terminals and GitHub dark mode.")
    p.add_argument("--preview", type=Path, metavar="PNG",
                   help="also write the processed greyscale image here")
    p.add_argument("--out", type=Path, help="write the art to a file as well as stdout")
    args = p.parse_args()

    if not args.image.exists():
        return f"no such file: {args.image}"

    im = prepare(args.image, crop=args.crop,
                 aspect_crop=None if args.crop else args.aspect_crop,
                 zoom=args.zoom, blur=args.blur, contrast=args.contrast,
                 vignette=not args.no_vignette)

    if args.preview:
        im.save(args.preview)
        print(f"# preview written to {args.preview}", file=sys.stderr)

    # Default ramp is dark→bright, so dense characters land on bright pixels,
    # which is what you want when the text itself is light on a dark background.
    ramp = RAMP[::-1] if args.invert else RAMP
    rows = to_ascii(im, args.width, ramp, args.aspect)

    art = "\n".join(rows)
    print(art)
    if args.out:
        args.out.write_text(art + "\n", encoding="utf-8")
        print(f"# written to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
