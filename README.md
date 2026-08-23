# ascii-portrait

Turn a photo into ASCII art that still looks like a person.

```
......:.::::::-----====++++++=---+==++++****+**++*+++++====-:::--:....
....:::..:::::::----==-===--:-=++#**###***####**++++++++===------:::::
....:::.:::::-------====--:.:-::-==*%@@%****#%%#*+++++=+===------:::::
..:.:::.::::------==--::..     .:-+#%#%*-::-=+*###*++=+=====------::::
::::::::::------=-::.        .:-=**+=:::    ..:=*#%*+=++=+===------:::
::::::::---=====:.         ..:-++++-:           .-*###++=======------:
::-:::-------=-.          ..  ..::-=----:..      .-*%%%#**++++========
::--:------==-          .:. ...:-==+*#%%%##+=-.   .=*%%%%##*+=+=+=====
:::-------:::         .-+=::::-==+**#%%@@@@@@@%*=. :*%%%%%%#+=++++==++
---=---==-=-.       .:-==-:::-*++***#%%%@@@@@@@@@%+--+###%%%#**++*+++=
---=--=--=-.       .::--::::-=++**+*###%%@@@@@@@@@@@*--+*#%%%%#*++**++
-==-:-=--:.       :::-:.:::---==+++**###%%@@@@@@@@@@@@*:+**#%%%*******
-=+=----...   .. :-:::..::--===+++++*#**#%@@@@@@@@@@@@@#*@%*+##*****++
=-+--==: .    :..=::::::::-==+++**++++*#%@@@@@@@@@@@@@@@%@@@%#*+*##+++
==+-..:  .  ..: :-:.::....::=++++++++*######%%%%@@@@@@@@#@@@@@@#+**=+*
=-+=-:   .  ....::::.:..    .::--======-::::-=+#%@@@@@@@*%@@@@@%++==+*
--=-:.       ......::::-:::. ....:=*#**++===++#%@@@@@@@@++@@@##@%#****
--=-..       .:......:.....     .:*@@@@*-:::..:=*#%@@@@@#-%%#**%@%****
::=+-:.       :..... .. .       .-#@@@@*-..:...-##%@@@@@@*##%%%@%++++*
--+==--:.     ..  ..........   .:=#@@@@@%#++++*%@@@@@@@@@%%%%@%%#+*+*+
==+=====-:         ...:.........:+@@@@@@@@@@%%%%%@@@@@@@@@@@@@%%#*****
==---=-:::.       ....::........-*%@@@@@@@@@%%%@@@@@@@@@@@#%@@%%#*****
=--------:.      ..:::::::::...:=*#@@@@@@@@%%%%@@@@@@@@@@@#%%##**+++++
=-=-----:--:    ...::::::::.::::-=+%%##@@@@%**#@@@@@@@@@@@%@%*+**++*++
---::-=-::--.  ...:::::-::......:-=*#**%@@@@%##%@@@@@@@@@%%%%*+++=++++
:--:-----=---: ...:::::...    .:==--*%@@@%@%%%%%@@@@@@@%%%%%#++++==+++
:------=====++- ...::.  ......:-==--=+##%######%%%@@@%%%%#***+++++++++
:-:------====+=. .... ..........::---===+**+==+***%%%%%%%*+*+-=+======
:-:::----=====+-  ........    ..:---=++*##%#**+++#%%%%%%*=+*+-=+=-:-=-
:::::-----======.  ..........:::--==++#@@@@@@%***%%%%%%#-:=+*=-===----
..:::::::----===:  ..  ...:::---=-===*#%%%%%%#*++#%%###+-:-++==-------
...::::::::::----:       ..:::::-:-==*#%%%%%#+==+*#####==--====---::::
. ...::::..::::::..        .....:::-=+*##%%#*+=-=*##***--.:------:::::
  .........:::::.....        ...:----==+*#*++=+=+*****+-:::::::::::..:
  .........:::::.:::..         .:::::-==========+**++++---:::::::.....
  .............:::::....       ......::::::---=++++++==-:::::::.......
   . ...........:::........         .....:-==+++++=====:.::::.........
      ...........    ..............::-==+++++++======---:....  .......
          .....       ...........::-==++++++=======------: .
```

Pillow is the only dependency. No ML, no face detection, no external services.

```bash
pip install -r requirements.txt
python ascii_portrait.py photo.jpg
```

## Why the naive version doesn't work

Everyone writes this program the same way: map pixel brightness to a character
from a density ramp, print the grid. On a synthetic test image it works. On an
actual photograph it produces mud.

Three reasons, and the fixes are more interesting than the mapping itself.

### 1. You must blur before downsampling

You are reducing a 4000px image to an 80-column grid — discarding about 99.9% of
the pixels. Any detail finer than one output cell cannot be represented, so it
aliases into random speckle. A brick wall, foliage, or fabric texture will
absolutely wreck the output.

Blurring first (radius ~2px) throws that detail away deliberately instead of
letting it turn to noise. Counterintuitive, and it's the single biggest quality
win in the pipeline.

### 2. Character cells aren't square

A monospace cell is roughly twice as tall as it is wide. Resize to `width x width`
and every face comes out stretched into something ghoulish:

```python
height = int(width * (source_h / source_w) * 0.47)
```

`0.47` suits GitHub's monospace stack; ~0.5 is right for most terminals. It's
exposed as `--aspect` because it genuinely varies by font.

### 3. The background competes with the subject

A portrait has a subject and a background of roughly similar brightness. Reduced
to ten shades, they merge and you get a rectangle of noise with a vague face in it.

The fix is a vignette — multiply by a soft elliptical mask so the edges fade to
black. The subject ends up the only region holding contrast. It's crude compared
to segmentation, but it needs no model, no network call, and about eight lines:

```python
mask = Image.new("L", (w, h), 0)
ImageDraw.Draw(mask).ellipse([...], fill=255)
mask = mask.filter(ImageFilter.GaussianBlur(w * 0.13))
im = Image.composite(im, black, mask)
```

Use `--no-vignette` for landscapes, where the background *is* the subject.

## Dark mode vs light mode

The ramp direction is an aesthetic choice with no universally correct answer:

| | Dense characters land on | Correct for |
|---|---|---|
| default | bright areas | dark terminals, GitHub dark mode |
| `--invert` | dark areas | white backgrounds, printed output |

On a dark background `@` reads as a bright blob; on white it reads as a dark one.
Same data, opposite image. If your README will be viewed in both themes, pick the
one matching your audience — you can't satisfy both in a code block.

## Framing

There is no face detection, so a subject that's small in frame needs help:

```bash
python ascii_portrait.py photo.jpg --zoom 2.0              # tighten the auto-crop
python ascii_portrait.py photo.jpg --crop 738,1250,2488,3350   # exact pixels
```

Use `--preview out.png` to write the processed greyscale image. Iterating on that
is far quicker than squinting at 40 lines of punctuation trying to work out why
your chin is missing.

## Options

```
--width N          output columns (default 72)
--crop L,T,R,B     explicit crop box in source pixels
--zoom N           tighten the auto-crop, e.g. 2.0
--aspect-crop R    auto center-crop to this width/height ratio
--aspect R         character cell width/height (default 0.47)
--blur R           pre-downsample blur radius (default 2.2)
--contrast N       contrast boost (default 1.25)
--no-vignette      keep the background
--invert           dense characters for dark areas
--preview PNG      write the processed greyscale image
--out FILE         write the art to a file
```

## License

MIT
