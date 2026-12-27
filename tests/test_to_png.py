"""Run with:  python -m unittest discover tests"""
import importlib.util
import os
import tempfile
import unittest
from importlib.machinery import SourceFileLoader

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
loader = SourceFileLoader("to_png", os.path.join(HERE, "..", "To Png.pyw"))
app = importlib.util.module_from_spec(importlib.util.spec_from_loader("to_png", loader))
loader.exec_module(app)
app.register_extras()


class ToPng(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.out = os.path.join(self.dir, "out")

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, name):
        return os.path.join(self.dir, name)

    def convert(self, name):
        with Image.open(app.to_png(self.path(name), self.out)) as im:
            im.load()
            self.assertEqual(im.format, "PNG")
            return im

    def test_common_formats(self):
        red = Image.new("RGB", (64, 48), (200, 30, 30))
        for ext in "jpg jpeg jfif webp png bmp dib gif tif tiff ico icns avif heic jxl tga jp2 dds qoi ppm pcx sgi".split():
            with self.subTest(ext):
                name = "pic." + ext
                src = red.resize((128, 128)) if ext == "icns" else red
                src.save(self.path(name), **({"format": "HEIF"} if ext == "heic" else {}))
                r, g, b = self.convert(name).convert("RGB").getpixel((20, 20))
                self.assertTrue(abs(r - 200) < 12 and abs(g - 30) < 12 and abs(b - 30) < 12, (r, g, b))

    def test_location_and_camera_details_are_removed(self):
        exif = Image.Exif()
        exif[0x010F] = "SecretPhone"
        exif.get_ifd(0x8825)[1] = "N"
        exif.get_ifd(0x8825)[2] = (41.0, 54.0, 1.0)
        pic = Image.new("RGB", (40, 30), "blue")
        for name in ("gps.jpg", "gps.webp", "gps.png", "gps.tif", "gps.heic"):
            with self.subTest(name):
                pic.save(self.path(name), exif=exif, **({"format": "HEIF"} if name.endswith("heic") else {}))
                out = app.to_png(self.path(name), self.out)
                with Image.open(out) as im:
                    self.assertEqual(dict(im.getexif()), {})
                with open(out, "rb") as f:
                    self.assertNotIn(b"SecretPhone", f.read())

    def test_sideways_photo_is_turned(self):
        exif = Image.Exif()
        exif[0x0112] = 6
        Image.new("RGB", (40, 20)).save(self.path("side.jpg"), exif=exif)
        self.assertEqual(self.convert("side.jpg").size, (20, 40))

    def test_transparency_is_kept(self):
        im = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
        im.paste((255, 0, 0, 255), (0, 0, 5, 10))
        for name in ("a.webp", "a.gif", "a.png"):
            with self.subTest(name):
                im.save(self.path(name), **({"lossless": True} if name.endswith("webp") else {}))
                got = self.convert(name).convert("RGBA")
                self.assertEqual(got.getpixel((9, 5))[3], 0)
                self.assertEqual(got.getpixel((1, 5))[3], 255)

    def test_print_and_16_bit_images(self):
        Image.new("CMYK", (10, 10), (0, 255, 255, 0)).save(self.path("print.jpg"))
        self.assertEqual(self.convert("print.jpg").mode, "RGB")
        for mode in ("I;16", "I;16B"):
            Image.new(mode, (4, 4), 30000).save(self.path("deep.tif"))
            self.assertEqual(self.convert("deep.tif").getpixel((0, 0)), 30000)
        im = Image.new("F", (2, 1))
        im.putpixel((0, 0), -5.0)
        im.putpixel((1, 0), 5.0)
        im.save(self.path("float.tif"))
        got = self.convert("float.tif")
        self.assertEqual((got.getpixel((0, 0)), got.getpixel((1, 0))), (0, 255))

    def test_svg(self):
        with open(self.path("s.svg"), "w") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10"><rect width="10" height="10" fill="red"/></svg>')
        im = self.convert("s.svg")
        self.assertEqual(im.size, (1024, 512))
        self.assertEqual(im.getpixel((100, 100)), (255, 0, 0, 255))
        self.assertEqual(im.getpixel((900, 100))[3], 0)

    def test_svg_cannot_read_other_files(self):
        Image.new("RGB", (10, 10), "red").save(self.path("private.png"))
        for ref in ("private.png", self.path("private.png"), "file://" + self.path("private.png")):
            with self.subTest(ref):
                with open(self.path("spy.svg"), "w") as f:
                    f.write('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                            f'width="10" height="10"><image width="10" height="10" xlink:href="{ref}"/></svg>')
                self.assertEqual(self.convert("spy.svg").convert("RGBA").getextrema()[3], (0, 0))

    def test_svg_hidden_link_and_embedded_picture(self):
        import base64
        Image.new("RGB", (10, 10), "red").save(self.path("private.png"))
        with open(self.path("private.png"), "rb") as f:
            data = base64.b64encode(f.read()).decode()
        svg = ('<!DOCTYPE svg [<!ENTITY p "{}">]><svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
               '<image width="10" height="10" href="&p;"/></svg>')
        for ref, alpha in ((self.path("private.png"), 0), ("data:image/png;base64," + data, 255)):
            with open(self.path("e.svg"), "w") as f:
                f.write(svg.format(ref))
            self.assertEqual(self.convert("e.svg").convert("RGBA").getpixel((500, 500))[3], alpha)

    def test_eps_is_refused(self):
        Image.new("RGB", (10, 10)).save(self.path("x.eps"))
        os.rename(self.path("x.eps"), self.path("x.jpg"))
        with self.assertRaises(Exception):
            app.to_png(self.path("x.jpg"), self.out)

    def test_nothing_is_overwritten(self):
        Image.new("RGB", (5, 5)).save(self.path("same.bmp"))
        names = [os.path.basename(app.to_png(self.path("same.bmp"), self.out)) for _ in range(3)]
        self.assertEqual(names, ["same.png", "same (1).png", "same (2).png"])

    def test_broken_file_leaves_nothing_behind(self):
        with open(self.path("bad.jpg"), "wb") as f:
            f.write(b"not a picture")
        with self.assertRaises(Exception):
            app.to_png(self.path("bad.jpg"), self.out)
        self.assertFalse(os.path.exists(self.out) and os.listdir(self.out))


if __name__ == "__main__":
    unittest.main()
