# To Png

A small Windows app that turns almost any image into a PNG. Drop pictures or a whole folder on the window and they convert right away.

I made it because online converters want you to upload your pictures to someone else's server. This one does everything on your own computer.

## What it opens

| Kind | Types |
| --- | --- |
| Everyday | JPG, WEBP, PNG, GIF, BMP, TIFF, ICO |
| Phones | HEIC, HEIF, AVIF |
| Design | SVG, PSD, ICNS, TGA, DDS |
| Newer formats | JPEG XL, QOI, JPEG 2000 |
| Camera RAW | DNG, CR2, CR3, NEF, ARW, RAF, ORF, RW2, PEF, SRW |

Animated GIF and WEBP files give you the first frame. PSD files give you the flattened picture.

## Install (Windows)

1. Install **Python 3** from [python.org](https://www.python.org/downloads/). Tick **"Add python.exe to PATH"** during setup.
2. On this page, press **Code**, then **Download ZIP**, and unzip it anywhere.
3. Double-click **`Start To Png.bat`**.

The first start takes about a minute while it installs its image libraries. After that it opens straight away.

## Privacy and safety

- Pictures never leave your computer. The internet is used only to install the libraries on first start.
- GPS location, camera details, dates and comments are left out of the PNG.
- SVG files can point at other files on your PC. Those links are removed before the drawing is opened.
- EPS files are refused, because opening one means running it through another program.
- Oversized "bomb" images are refused before they can fill your memory.
- Your originals are never changed, and existing files are never overwritten.
- Git ignores everything in this folder except the app itself, so converted pictures can't be uploaded by accident.

## Good to know

- Transparency, 16-bit greyscale and colour profiles are kept. CMYK print images are converted to screen colours.
- Small SVGs are drawn at 1024 pixels on their longest side so they stay sharp.
- If a format's library can't be installed, the rest still work. To try again, delete `to_png_setup.json`.

## Tests

    pip install -r requirements.txt
    python -m unittest discover tests

## License

[MIT](LICENSE) for this app. The libraries it installs have their own licenses.
