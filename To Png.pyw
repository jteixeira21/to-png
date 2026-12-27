"""To Png - turn WEBP, JPG, HEIC, SVG, camera RAW and other images into PNG.

Drop images (or a folder of them) on the window, or click "Add images...".
They're converted right away. By default the PNGs go in this program's folder;
"Change..." picks another folder. Nothing is ever overwritten: a name that's taken gets " (1)", " (2)"...

Everything happens on this computer. Hidden details in photos (GPS location, camera, dates) are left out of the PNGs.
"""
import io
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_NAME = "To Png"
HERE = os.path.dirname(os.path.abspath(__file__))
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SETUP_FILE = os.path.join(HERE, "to_png_setup.json")   # remembers extras that couldn't be installed

SVG_EXTS = {".svg", ".svgz"}
RAW_EXTS = {".dng", ".cr2", ".cr3", ".nef", ".arw", ".raf", ".orf", ".rw2", ".pef", ".srw"}
IMAGE_EXTS = {".webp", ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".apng", ".bmp", ".dib", ".gif", ".tif", ".tiff",
              ".ico", ".cur", ".icns", ".avif", ".heic", ".heif", ".hif", ".jxl", ".tga", ".jp2", ".j2k", ".jpx",
              ".psd", ".dds", ".qoi", ".ppm", ".pgm", ".pbm", ".pnm", ".pcx", ".sgi", ".xbm", ".xpm"} | SVG_EXTS | RAW_EXTS
BLOCKED_FORMATS = {"EPS", "WMF", "PDF", "MPEG"}   # EPS hands the file to another program to run, so it's not allowed
MAX_PIXELS = 300_000_000          # bigger than any phone photo; stops booby-trapped files from eating all the memory
SVG_SMALLEST = 1024               # small SVGs are drawn with their longest side at least this many pixels

NEEDED = [("PIL", "pillow>=11.3")]
OPTIONAL = [("tkinterdnd2", "tkinterdnd2"),        # drag and drop onto the window
            ("pillow_heif", "pillow-heif"),        # iPhone photos (.heic)
            ("pillow_jxl", "pillow-jxl-plugin"),   # JPEG XL (.jxl)
            ("resvg_py", "resvg-py"),              # SVG drawings
            ("rawpy", "rawpy")]                    # camera RAW photos


# ---------------------------------------------------------------------------
# First run: install Pillow (and the extras) with a small "please wait" window
# ---------------------------------------------------------------------------
def python_exe():
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        candidate = exe[:-len("pythonw.exe")] + "python.exe"
        if os.path.exists(candidate):
            return candidate
    return exe


def missing(packages):
    out = []
    for module, pip_name in packages:
        try:
            __import__(module)
        except Exception:
            out.append(pip_name)
    return out


def pip_install(names):
    r = subprocess.run([python_exe(), "-m", "pip", "install", "--disable-pip-version-check",
                        "--only-binary", ":all:", *names],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    return r.returncode == 0, (r.stderr or r.stdout)[-1500:]


def failed_extras():
    """Extras that didn't install last time on this Python, so we don't retry (and wait) on every start."""
    try:
        with open(SETUP_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        return set(saved["failed"]) if saved["python"] == sys.version else set()
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def install_first():
    skip = failed_extras()
    need, extra = missing(NEEDED), [n for n in missing(OPTIONAL) if n not in skip]
    if not need and not extra:
        return
    result = {}

    def work():
        if need:
            result["need"] = pip_install(need)
        failed = [name for name in extra if not pip_install([name])[0]]   # one failing doesn't stop the rest
        if failed and result.get("need", (True, ""))[0]:
            try:
                with open(SETUP_FILE, "w", encoding="utf-8") as f:
                    json.dump({"python": sys.version, "failed": sorted(skip | set(failed))}, f)
            except OSError:
                pass

    splash = tk.Tk()
    splash.title(APP_NAME)
    ttk.Label(splash, text="Getting ready (first run only, about a minute)...", padding=24).pack()
    t = threading.Thread(target=work, daemon=True)
    t.start()

    def check():
        if t.is_alive():
            splash.after(200, check)
        else:
            splash.destroy()
    splash.after(200, check)
    splash.mainloop()
    if need and not result.get("need", (False, ""))[0]:
        messagebox.showerror(APP_NAME, "Couldn't install Pillow, which this needs to read images.\n\n"
                             "Check your internet connection and try again.\n\n" + result.get("need", ("", ""))[1])
        sys.exit(1)


# ---------------------------------------------------------------------------
# The conversion
# ---------------------------------------------------------------------------
def free_name(folder, stem):
    path = os.path.join(folder, stem + ".png")
    n = 1
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({n}).png")
        n += 1
    return path


def register_extras():
    """Teach Pillow the extra formats, when they're installed."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS // 2       # Pillow refuses at twice this number
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except Exception:
        pass
    try:
        import pillow_jxl  # noqa: F401
    except Exception:
        pass


def open_svg(src):
    try:
        import resvg_py
    except ImportError:
        raise ValueError("SVG support isn't installed")
    from PIL import Image
    import tempfile
    with tempfile.TemporaryDirectory() as empty:
        with open(src, "rb") as f:
            data = f.read(50_000_001)
        if data[:2] == b"\x1f\x8b":                 # .svgz is a zipped SVG
            import gzip
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as z:
                data = z.read(50_000_001)
        if len(data) > 50_000_000:
            raise ValueError("that SVG is too big")
        text = self_contained(data)
        w, h = svg_size(text)
        if w and h:
            scale = max(1, SVG_SMALLEST / max(w, h))
            if w * h * scale * scale > MAX_PIXELS:
                raise ValueError("that SVG is too big")
            png = resvg_py.svg_to_bytes(svg_string=text, resources_dir=empty, width=max(1, round(w * scale)))
        else:
            png = resvg_py.svg_to_bytes(svg_string=text, resources_dir=empty, width=SVG_SMALLEST)
    return Image.open(io.BytesIO(bytes(png)))


def self_contained(data):
    """An SVG can point at other files on the PC. Keep only links inside itself and pictures embedded in it."""
    import re
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise ValueError("not a readable SVG")
    allowed = re.compile(r"\s*(#|data:image/(png|jpe?g|gif|webp)[;,])", re.I)
    for node in root.iter():
        for key in [k for k in node.attrib if k.rpartition("}")[2] == "href"]:
            if not allowed.match(node.attrib[key]):
                del node.attrib[key]
    return ET.tostring(root, encoding="unicode")


def svg_size(text):
    """The drawing's own width and height in pixels, or (None, None)."""
    import re
    tag = re.search(r"<(?:\w+:)?svg\b[^>]*>", text)
    if not tag:
        raise ValueError("not a readable SVG")
    unit = {"": 1, "px": 1, "pt": 4 / 3, "pc": 16, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4}

    def side(name):
        m = re.search(r"\s" + name + r"\s*=\s*[\"']\s*([\d.]+)\s*([a-z]*)\s*[\"']", tag.group(0))
        return float(m.group(1)) * unit[m.group(2)] if m and m.group(2) in unit else None
    w, h = side("width"), side("height")
    if not (w and h):
        box = re.search(r"viewBox\s*=\s*[\"']\s*([^\"']+)", tag.group(0))
        nums = re.split(r"[\s,]+", box.group(1).strip()) if box else []
        if len(nums) != 4:
            return None, None
        bw, bh = float(nums[2]), float(nums[3])
        if bw <= 0 or bh <= 0:
            return None, None
        w, h = (w, w * bh / bw) if w else (h * bw / bh, h) if h else (bw, bh)
    return w, h


def open_raw(src):
    try:
        import rawpy
    except ImportError:
        raise ValueError("camera RAW support isn't installed")
    from PIL import Image
    with rawpy.imread(src) as raw:
        return Image.fromarray(raw.postprocess(use_camera_wb=True))


def open_image(src):
    from PIL import Image
    ext = os.path.splitext(src)[1].lower()
    if ext in SVG_EXTS:
        return open_svg(src)
    if ext in RAW_EXTS:
        return open_raw(src)
    Image.init()
    return Image.open(src, formats=[f for f in Image.OPEN if f not in BLOCKED_FORMATS])


def to_srgb(im, icc):
    """CMYK (print) pictures to normal screen colours, using their own colour profile when they have one."""
    if icc:
        try:
            from PIL import ImageCms
            return ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                             ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            pass
    return im.convert("RGB")


def to_png(src, out_folder):
    """Convert one image. Returns the new file's path."""
    from PIL import Image, ImageOps
    with open_image(src) as im:
        im.seek(0)                                    # animated WEBP/GIF: the first frame
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im) or im        # phone photos: keep them the right way up
        # Transparency comes in several forms (an alpha channel in WEBP/PNG/TIFF/AVIF, a "see-through
        # colour" in GIF and palette images). All of them become a real alpha channel in the PNG.
        has_alpha = im.mode in ("RGBA", "RGBa", "LA", "La", "PA") or "transparency" in im.info
        if has_alpha:
            if im.mode not in ("RGBA", "LA"):
                im = im.convert("RGBA")
        elif im.mode == "CMYK":
            im, icc = to_srgb(im, icc), None          # a print profile would give wrong colours in a PNG
        elif im.mode.startswith("I;16") or im.mode == "I":
            im = im.convert("I")                      # 16-bit greyscale: keep all its detail
            low, high = im.getextrema()
            im = im.convert("I;16") if low >= 0 and high <= 65535 else stretch(im, low, high)
        elif im.mode == "F":
            im = stretch(im, *im.getextrema())
        elif im.mode == "1":
            im = im.convert("L")
        elif im.mode not in ("RGB", "L"):
            im = im.convert("RGB")                    # YCbCr, LAB, palette without transparency...
        # Copy only the pixels, so GPS location, camera details, dates and comments stay behind
        clean = Image.new(im.mode, im.size)
        clean.paste(im)
    os.makedirs(out_folder, exist_ok=True)
    out = free_name(out_folder, os.path.splitext(os.path.basename(src))[0])
    try:
        clean.save(out, "PNG", **({"icc_profile": icc} if icc else {}))
    except Exception:
        if os.path.exists(out):
            os.remove(out)                            # don't leave half a picture behind
        raise
    return out


def stretch(im, low, high):
    """Scientific images can hold any numbers: map the smallest to black and the largest to white."""
    span = (high - low) or 1
    return im.convert("F").point(lambda v: v * (255 / span) + (-low * 255 / span)).convert("L")


def image_files(paths):
    """Files as given, plus the images inside any folder that was given."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            out += sorted(os.path.join(p, f) for f in os.listdir(p)
                          if os.path.splitext(f)[1].lower() in IMAGE_EXTS)
        elif os.path.isfile(p):
            out.append(p)
    return out


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------
def make_root():
    try:
        from tkinterdnd2 import TkinterDnD
        return TkinterDnD.Tk(), True
    except Exception:
        return tk.Tk(), False


class App:
    def __init__(self, root, can_drop):
        self.root = root
        self.jobs = queue.Queue()
        self.results = queue.Queue()
        self.out_folder = tk.StringVar(value=HERE)
        self.done_count = 0
        root.title(APP_NAME)
        root.minsize(560, 380)
        register_extras()

        top = ttk.Frame(root, padding=(12, 12, 12, 0))
        top.pack(fill="x")
        ttk.Label(top, text="Save PNGs to:").pack(side="left")
        ttk.Entry(top, textvariable=self.out_folder).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(top, text="Change...", command=self.pick_folder).pack(side="left")
        ttk.Button(top, text="This folder", command=lambda: self.out_folder.set(HERE)).pack(side="left", padx=(4, 0))

        drop_text = ("Drop images or a folder here\n\nWEBP, JPG, HEIC, AVIF, SVG, GIF, TIFF, PSD, RAW...\n"
                     if can_drop else "Click \"Add images...\" below\n\n(drag and drop wasn't available)\n")
        self.drop = tk.Label(root, text=drop_text, relief="groove", bd=2, bg="#f4f6fa", fg="#445",
                             font=("Segoe UI", 11), height=5, cursor="hand2")
        self.drop.pack(fill="x", padx=12, pady=10)
        self.drop.bind("<Button-1>", lambda _e: self.add_files())
        if can_drop:
            from tkinterdnd2 import DND_FILES
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self.dropped)

        mid = ttk.Frame(root, padding=(12, 0))
        mid.pack(fill="both", expand=True)
        self.table = ttk.Treeview(mid, columns=("file", "result"), show="headings", height=8)
        self.table.heading("file", text="Image")
        self.table.heading("result", text="Result")
        self.table.column("file", width=230)
        self.table.column("result", width=300)
        bar = ttk.Scrollbar(mid, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.table.bind("<Double-1>", self.show_in_folder)
        self.made = {}                                     # table row -> new PNG path

        bottom = ttk.Frame(root, padding=12)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Add images...", command=self.add_files).pack(side="left")
        ttk.Button(bottom, text="Open the PNG folder", command=self.open_folder).pack(side="left", padx=6)
        ttk.Button(bottom, text="Clear list", command=self.clear).pack(side="left")
        self.status = tk.StringVar(value="Double-click a row to find its PNG")
        ttk.Label(bottom, textvariable=self.status, foreground="#666").pack(side="right")

        threading.Thread(target=self.worker, daemon=True).start()
        self.root.after(100, self.poll)

    # ----- adding files -----
    def add_files(self):
        types = [("Images", " ".join("*" + e for e in sorted(IMAGE_EXTS))), ("All files", "*.*")]
        paths = filedialog.askopenfilenames(parent=self.root, title="Pick images to turn into PNG", filetypes=types)
        self.queue_paths(paths)

    def dropped(self, event):
        self.queue_paths(self.root.tk.splitlist(event.data))

    def queue_paths(self, paths):
        files = image_files(paths)
        if paths and not files:
            self.status.set("No images found in what you dropped.")
        out = self.out_folder.get().strip() or HERE
        for f in files:
            row = self.table.insert("", "end", values=(os.path.basename(f), "converting..."))
            self.table.see(row)
            self.jobs.put((row, f, out))

    # ----- converting (in the background so the window never freezes) -----
    def worker(self):
        while True:
            row, src, out = self.jobs.get()
            try:
                self.results.put((row, True, to_png(src, out)))
            except Exception as e:
                name = type(e).__name__
                msg = {"UnidentifiedImageError": "not an image this can read",
                       "DecompressionBombError": "that image is too big"}.get(name, str(e) or name)
                self.results.put((row, False, msg))

    def poll(self):
        while True:
            try:
                row, ok, info = self.results.get_nowait()
            except queue.Empty:
                break
            if not self.table.exists(row):
                continue
            name = self.table.set(row, "file")
            if ok:
                self.made[row] = info
                self.done_count += 1
                self.table.item(row, values=(name, "done -> " + os.path.basename(info)))
                self.status.set(f"{self.done_count} converted")
            else:
                self.table.item(row, values=(name, "failed: " + info))
        self.root.after(100, self.poll)

    # ----- buttons -----
    def pick_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="Where should the PNGs go?",
                                         initialdir=self.out_folder.get() or HERE)
        if folder:
            self.out_folder.set(os.path.normpath(folder))

    def open_folder(self):
        folder = self.out_folder.get().strip() or HERE
        if os.path.isdir(folder):
            if os.name == "nt":
                os.startfile(folder)
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", folder])

    def show_in_folder(self, _event=None):
        sel = self.table.selection()
        path = self.made.get(sel[0]) if sel else None
        if path and os.path.exists(path) and os.name == "nt":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])

    def clear(self):
        for row in self.table.get_children():
            self.table.delete(row)
        self.made.clear()


def main():
    install_first()
    root, can_drop = make_root()
    App(root, can_drop)
    root.mainloop()


if __name__ == "__main__":
    main()
