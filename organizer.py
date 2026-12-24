import ctypes, errno, json, math, os, queue, shutil, sys, threading, time
import tkinter as tk
from ctypes import wintypes as wt
from fnmatch import fnmatch
from pathlib import Path
from tkinter import filedialog

CONFIG = Path(os.getenv("APPDATA", str(Path.home()))) / "FlowClean" / "config.json"
SELF = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve()
TEMP = {".crdownload", ".part", ".tmp", ".partial", ".download"}
THEMES = {
    "Dark": {"bg": "#101113", "side": "#16171a", "text": "#ececee", "sub": "#8a8d93",
             "line": "#232529", "soft": "#212327", "off": "#35383e"},
    "Light": {"bg": "#ffffff", "side": "#f6f6f7", "text": "#18181b", "sub": "#71717a",
              "line": "#e9e9ec", "soft": "#efeff1", "off": "#d4d4d8"},
}
ACCENTS = {"Blue": "#3b82f6", "Green": "#22a55a", "Purple": "#8b5cf6", "Orange": "#ea7317", "Pink": "#db2777"}
TYPES = {
    "Images": ".jpg .jpeg .png .gif .webp .svg .ico .bmp .heic",
    "Videos": ".mp4 .mkv .avi .mov .webm",
    "Audio": ".mp3 .wav .ogg .flac .m4a",
    "Documents": ".pdf .docx .doc .txt .xlsx .pptx .csv",
    "Installers": ".exe .msi",
    "Archives": ".zip .rar .7z .tar .gz",
    "Code": ".py .js .html .css .json .java .cpp",
}
DEFAULTS = {
    "folders": [str(Path.home() / "Downloads")],
    "types": [{"on": n != "Code", "match": m, "dest": n} for n, m in TYPES.items()],
    "rules": [], "ignore": "", "theme": "Dark", "accent": "Blue", 
    "opacity": 100, "topmost": False, "close_to_tray": True, "start_hidden": False,
    "startup": False, "notify": True, "watch_on_launch": False, "interval": 5,
    "min_age": 5, "other": True, "by_date": False, "skip_hidden": True,
    "duplicates": "Rename", "geometry": "800x580", "total": 0,
}


def defaults():
    return json.loads(json.dumps(DEFAULTS))


def load():
    cfg = defaults()
    try:
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        CONFIG.replace(CONFIG.with_suffix(".bak"))
    return cfg


def route(cfg, name, ext):
    for r in cfg["rules"]:
        words = [w.strip() for w in r["match"].lower().split(",") if w.strip()]
        if r["on"] and r["dest"] and any(w in name for w in words):
            return r["dest"]
    for t in cfg["types"]:
        exts = ["." + e.lstrip("*.") for e in t["match"].lower().replace(",", " ").split()]
        if ext in exts:
            return t["dest"] if t["on"] else None
    return "Other" if cfg["other"] else None


def move(src, dst):
    try:
        src.rename(dst)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        try:  # different drive: copy, then delete the original
            shutil.copy2(src, dst)
            src.unlink()
        except OSError:
            dst.unlink(missing_ok=True)
            raise


def organize(cfg, preview):
    done, failed = [], []
    ignore = [p.strip().lower() for p in cfg["ignore"].split(",") if p.strip()]
    for base in map(Path, cfg["folders"]):
        try:
            items = list(base.iterdir())
        except OSError:
            failed.append(str(base))
            continue
        for f in items:
            name, ext = f.name.lower(), f.suffix.lower()
            try:
                if not f.is_file() or ext in TEMP or name == "desktop.ini" or f.resolve() == SELF:
                    continue
                if (cfg["skip_hidden"] and name.startswith(".")) or any(fnmatch(name, p) for p in ignore):
                    continue
                modified = f.stat().st_mtime
                if time.time() - modified < cfg["min_age"] or f.with_name(f.name + ".part").exists():
                    continue
                dest = route(cfg, name, ext)
                if not dest:
                    continue
                folder = base / dest
                if folder == base:
                    continue
                if cfg["by_date"]:
                    folder /= time.strftime("%Y-%m", time.localtime(modified))
                dst, n = folder / f.name, 1
                while dst.exists() and cfg["duplicates"] == "Rename":
                    dst, n = folder / f"{f.stem}_{n}{f.suffix}", n + 1
                if dst.exists():
                    continue
                if not preview:
                    folder.mkdir(parents=True, exist_ok=True)
                    move(f, dst)
                done.append((f, dst))
            except OSError:
                failed.append(f.name)
    return done, failed


ITEMS = [("Open", "show"), ("Clean now", "run"), ("Auto-watch", "toggle_watch"), ("Quit", "quit_app")]
PAGES = ["Home", "Folders", "Types", "Rules", "Settings"]


class Tray:
    """Windows tray icon using only the standard library."""

    def __init__(self, send, checked):
        self.send, self.checked, self.nid = send, checked, None
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        self.shell = ctypes.WinDLL("shell32")
        proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        class WindowClass(ctypes.Structure):
            _fields_ = [("style", wt.UINT), ("proc", proc_type), ("a", ctypes.c_int), ("b", ctypes.c_int),
                        ("instance", wt.HINSTANCE), ("icon", wt.HICON), ("cursor", wt.HANDLE),
                        ("brush", wt.HBRUSH), ("menu", wt.LPCWSTR), ("name", wt.LPCWSTR)]

        class NotifyData(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                        ("message", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                        ("state", wt.DWORD), ("mask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                        ("version", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("flags", wt.DWORD),
                        ("guid", ctypes.c_byte * 16), ("balloon", wt.HICON)]

        u.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.DefWindowProcW.restype = ctypes.c_ssize_t
        u.CreateWindowExW.argtypes = ([wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD] + [ctypes.c_int] * 4
                                      + [wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID])
        u.CreateWindowExW.restype = wt.HWND
        u.CreatePopupMenu.restype = wt.HMENU
        u.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
        u.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     wt.HWND, wt.LPVOID]
        u.DestroyMenu.argtypes = [wt.HMENU]
        u.SetForegroundWindow.argtypes = [wt.HWND]
        u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        k.GetModuleHandleW.argtypes = [wt.LPCWSTR]
        k.GetModuleHandleW.restype = wt.HMODULE
        self.shell.ExtractIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT]
        self.shell.ExtractIconW.restype = wt.HICON

        def handle(hwnd, message, wparam, lparam):
            if message != 0x8001:
                return u.DefWindowProcW(hwnd, message, wparam, lparam)
            if lparam == 0x0202:  # left click
                self.send("show")
            elif lparam == 0x0205:  # right click
                menu, point = u.CreatePopupMenu(), wt.POINT()
                for i, (text, action) in enumerate(ITEMS, 1):
                    tick = 8 if action == "toggle_watch" and self.checked() else 0
                    u.AppendMenuW(menu, tick, i, text)
                u.GetCursorPos(ctypes.byref(point))
                u.SetForegroundWindow(hwnd)
                pick = u.TrackPopupMenu(menu, 0x182, point.x, point.y, 0, hwnd, None)
                u.DestroyMenu(menu)
                u.PostMessageW(hwnd, 0, 0, 0)
                if pick:
                    self.send(ITEMS[pick - 1][1])
            return 0

        self.proc = proc_type(handle)
        instance = k.GetModuleHandleW(None)
        wc = WindowClass(proc=self.proc, instance=instance, name="FlowCleanTray")
        u.RegisterClassW(ctypes.byref(wc))
        hwnd = u.CreateWindowExW(0, wc.name, "", 0, 0, 0, 0, 0, None, None, instance, None)
        nid = NotifyData(hWnd=hwnd, uID=1, uFlags=7, message=0x8001, szTip="FlowClean")
        nid.cbSize = ctypes.sizeof(nid)
        nid.hIcon = self.shell.ExtractIconW(instance, sys.executable, 0)
        self.shell.Shell_NotifyIconW(0, ctypes.byref(nid))
        self.nid = nid
        msg = wt.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.DispatchMessageW(ctypes.byref(msg))

    def notify(self, text, title):
        if self.nid:
            self.nid.uFlags, self.nid.szInfo, self.nid.szInfoTitle = 0x10, text, title
            self.shell.Shell_NotifyIconW(1, ctypes.byref(self.nid))

    def stop(self):
        if self.nid:
            self.shell.Shell_NotifyIconW(2, ctypes.byref(self.nid))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = load()
        if not self.cfg.pop("glass", True):
            self.cfg["opacity"] = 100
        self.q, self.lines, self.undo_stack, self.images = queue.Queue(), [], [], {}
        self.busy, self.watching, self.next_run, self.tray = False, False, 0, None
        self.page, self.box, self.scroll, self.commit = "Home", None, None, lambda: None
        self.scale = self.winfo_fpixels("1i") / 96
        self.title("FlowClean")
        width, height = map(int, self.cfg["geometry"].split("x"))
        self.geometry(f"{self.px(width)}x{self.px(height)}")
        self.minsize(self.px(700), self.px(480))
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind_all("<MouseWheel>", self.wheel)
        if os.name == "nt":
            self.tray = Tray(lambda name: self.q.put(getattr(self, name)), lambda: self.watching)
            if self.cfg["start_hidden"] or "--tray" in sys.argv:
                self.withdraw()
        self.watching = self.cfg["watch_on_launch"]
        self.lines = ["Ready."]
        self.build()
        self.poll()

    # ---------- building blocks ----------
    def px(self, n):
        return round(n * self.scale)

    def pill(self, w, h, fill, bg, knob=None):
        """Smooth rounded shape, drawn once and cached."""
        key = (w, h, fill, bg, knob)
        if key not in self.images:
            def mix(a, b, t):
                t = min(max(t, 0), 1)
                return "#" + "".join(f"{int(int(a[i:i+2], 16) * (1 - t) + int(b[i:i+2], 16) * t):02x}"
                                     for i in (1, 3, 5))
            r, rows = h / 2, []
            for y in range(h):
                row = []
                for x in range(w):
                    d = math.hypot(x + .5 - min(max(x + .5, r), w - r), y + .5 - r)
                    color = mix(bg, fill, r - d + .5)
                    if knob is not None:
                        d = math.hypot(x + .5 - knob, y + .5 - r)
                        color = mix(color, "#ffffff", r - self.px(3) - d + .5)
                    row.append(color)
                rows.append("{" + " ".join(row) + "}")
            self.images[key] = tk.PhotoImage(width=w, height=h)
            self.images[key].put(" ".join(rows))
        return self.images[key]

    def label(self, parent, text="", color="text", size=10, family="Segoe UI", **kw):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=self.c.get(color, color),
                        font=(family, size), **kw)

    def click(self, widget, command):
        widget.configure(cursor="hand2")
        widget.bind("<Button-1>", lambda e: self.after_idle(command))
        return widget

    def link(self, parent, text, command, color="sub", **kw):
        return self.click(self.label(parent, text, color, **kw), command)

    def button(self, parent, text, command, primary=False):
        image = self.pill(self.px(112), self.px(36), self.accent if primary else self.c["soft"], parent["bg"])
        b = self.label(parent, text, "#ffffff" if primary else "text", image=image, compound="center", bd=0)
        return self.click(b, command)

    def toggle(self, parent, value, command):
        w, state = tk.Label(parent, bg=parent["bg"], bd=0, cursor="hand2"), [value]

        def draw():
            wide, high = self.px(38), self.px(22)
            w.configure(image=self.pill(wide, high, self.accent if state[0] else self.c["off"],
                                        parent["bg"], wide - high / 2 if state[0] else high / 2))

        def flip(event):
            state[0] = not state[0]
            draw()
            command(state[0])

        draw()
        w.bind("<Button-1>", flip)
        w.get = lambda: state[0]
        return w

    def entry(self, parent, value, width=10):
        frame = tk.Frame(parent, bg=self.c["bg"])
        e = tk.Entry(frame, width=width, bd=0, relief="flat", bg=self.c["bg"], fg=self.c["text"],
                     insertbackground=self.c["text"], font=("Segoe UI", 10))
        e.insert(0, value)
        e.pack(fill="x", ipady=self.px(4))
        tk.Frame(frame, bg=self.c["line"], height=1).pack(fill="x")
        e.bind("<Return>", lambda event: self.commit())
        return frame, e

    def scroller(self):
        canvas = tk.Canvas(self.main, bg=self.c["bg"], highlightthickness=0, yscrollincrement=self.px(30))
        inner = tk.Frame(canvas, bg=self.c["bg"])
        window = canvas.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=(0, 0, 0, e.height)))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        canvas.pack(fill="both", expand=True)
        self.scroll = (canvas, inner)
        return inner

    def wheel(self, event):
        if self.scroll and self.scroll[1].winfo_reqheight() > self.scroll[0].winfo_height():
            self.scroll[0].yview_scroll(-1 if event.delta > 0 else 1, "units")

    # ---------- layout ----------
    def mode(self):
        if self.cfg["theme"] != "System":
            return self.cfg["theme"]
        try:
            import winreg
            path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return "Light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "Dark"
        except (ImportError, OSError):
            return "Dark"

    def build(self):
        for w in self.winfo_children():
            w.destroy()
        self.scroll, self.commit = None, lambda: None
        mode = self.mode()
        self.c = THEMES[mode]
        self.accent = ACCENTS.get(self.cfg["accent"], ACCENTS["Blue"])
        self.configure(bg=self.c["bg"])
        self.attributes("-alpha", self.cfg["opacity"] / 100)
        self.attributes("-topmost", self.cfg["topmost"])
        if os.name == "nt":
            self.update_idletasks()
            dark = ctypes.c_int(mode == "Dark")
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), 4)
        side = tk.Frame(self, bg=self.c["side"], width=self.px(170))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.label(side, "FlowClean", size=13, family="Segoe UI Semibold", anchor="w").pack(
            fill="x", padx=self.px(24), pady=(self.px(26), self.px(22)))
        for name in PAGES:
            active = name == self.page
            self.link(side, ("●  " if active else "     ") + name, lambda n=name: self.show_page(n),
                      "text" if active else "sub", anchor="w").pack(fill="x", padx=self.px(18), pady=self.px(5))
        self.main = tk.Frame(self, bg=self.c["bg"])
        self.main.pack(side="left", fill="both", expand=True, padx=self.px(36), pady=self.px(26))
        self.label(self.main, self.page, size=18, family="Segoe UI Semibold", anchor="w").pack(
            fill="x", pady=(0, self.px(16)))
        if self.page == "Home":
            self.home()
        elif self.page == "Folders":
            self.folders()
        elif self.page == "Settings":
            self.settings()
        else:
            self.table(self.page.lower())

    def show_page(self, name):
        self.commit()
        self.page = name
        self.build()

    def refresh(self):
        if self.page == "Home":
            self.build()

    def home(self):
        m = self.main
        self.label(m, str(self.cfg["total"]), size=36, family="Segoe UI Light", anchor="w").pack(fill="x")
        self.label(m, "files organized", "sub", anchor="w").pack(fill="x")
        row = tk.Frame(m, bg=self.c["bg"])
        row.pack(fill="x", pady=self.px(20))
        self.button(row, "Clean now", self.run, True).pack(side="left")
        self.button(row, "Preview", lambda: self.run(preview=True)).pack(side="left", padx=self.px(8))
        self.link(row, "Undo", self.undo).pack(side="left", padx=self.px(8))
        self.toggle(row, self.watching, lambda v: self.toggle_watch()).pack(side="right")
        self.label(row, "Auto-watch", "sub").pack(side="right", padx=self.px(10))
        tk.Frame(m, bg=self.c["line"], height=1).pack(fill="x")
        self.box = tk.Text(m, bd=0, highlightthickness=0, bg=self.c["bg"], fg=self.c["sub"],
                           font=("Segoe UI", 10), spacing1=self.px(6), wrap="word", height=1)
        self.box.pack(fill="both", expand=True, pady=(self.px(8), 0))
        self.show_log()

    def show_log(self):
        if self.box and self.box.winfo_exists():
            self.box.configure(state="normal")
            self.box.delete("1.0", "end")
            self.box.insert("end", "\n".join(self.lines))
            self.box.see("end")
            self.box.configure(state="disabled")

    def log(self, text):
        self.lines = (self.lines + [text])[-200:]
        self.show_log()

    def folders(self):
        self.link(self.main, "+ Add folder", self.add_folder, self.accent, anchor="w").pack(fill="x")
        box = self.scroller()
        for folder in self.cfg["folders"]:
            row = tk.Frame(box, bg=self.c["bg"])
            row.pack(fill="x", pady=self.px(10))
            self.link(row, "Remove", lambda f=folder: self.remove_folder(f)).pack(side="right")
            self.label(row, folder, anchor="w").pack(side="left")
            tk.Frame(box, bg=self.c["line"], height=1).pack(fill="x")

    def add_folder(self):
        path = filedialog.askdirectory()
        if not path or path in self.cfg["folders"]:
            return
        if Path(path).parent == Path(path):
            self.page = "Home"
            self.build()
            return self.log("Whole drives can't be added.")
        self.cfg["folders"].append(path)
        self.save()
        self.build()

    def remove_folder(self, folder):
        self.cfg["folders"].remove(folder)
        self.save()
        self.build()

    def table(self, key):
        rows = []

        def commit(*_):
            self.cfg[key] = [{"on": t.get(), "match": m.get(), "dest": d.get().strip()} for t, m, d in rows]
            self.save()

        def change(index=None):
            commit()
            if index is None:
                self.cfg[key].append({"on": True, "match": "", "dest": ""})
            else:
                del self.cfg[key][index]
            self.save()
            self.build()

        def browse(e):
            path = filedialog.askdirectory()
            if path:
                e.delete(0, "end")
                e.insert(0, path)
                commit()

        hint = ("Keywords (invoice, receipt) → folder. Rules beat types." if key == "rules"
                else "Extensions → folder. Switch off to leave those files alone.")
        self.label(self.main, hint, "sub", anchor="w").pack(fill="x")
        self.link(self.main, "+ Add", change, self.accent, anchor="w").pack(fill="x", pady=self.px(10))
        box = self.scroller()
        box.columnconfigure(1, weight=3)
        box.columnconfigure(2, weight=2)
        for i, item in enumerate(self.cfg[key]):
            t = self.toggle(box, item["on"], commit)
            match_frame, match = self.entry(box, item["match"])
            dest_frame, dest = self.entry(box, item["dest"])
            rows.append((t, match, dest))
            t.grid(row=i, column=0, pady=self.px(7))
            match_frame.grid(row=i, column=1, sticky="ew", padx=self.px(12))
            dest_frame.grid(row=i, column=2, sticky="ew")
            self.link(box, "Browse", lambda e=dest: browse(e)).grid(row=i, column=3, padx=self.px(8))
            self.link(box, "✕", lambda n=i: change(n)).grid(row=i, column=4)
        self.commit = commit

    def settings(self):
        box = self.scroller()

        def heading(text):
            self.label(box, text, "sub", 9, anchor="w").pack(fill="x", pady=(self.px(18), self.px(4)))

        def row(text):
            r = tk.Frame(box, bg=self.c["bg"])
            r.pack(fill="x", pady=self.px(9))
            self.label(r, text).pack(side="left")
            tk.Frame(box, bg=self.c["line"], height=1).pack(fill="x")
            return r

        def switch(text, key):
            self.toggle(row(text), self.cfg[key], lambda v: self.set(key, v)).pack(side="right")

        def choice(text, key, values):
            r = row(text)
            for v in reversed(values):
                self.link(r, v, lambda v=v: self.set(key, v),
                          self.accent if self.cfg[key] == v else "sub").pack(side="right", padx=self.px(8))

        def stepper(text, key, low, high, step, unit):
            r = row(text)

            def bump(d):
                self.set(key, min(max(self.cfg[key] + d, low), high))
                value.configure(text=f"{self.cfg[key]}{unit}")

            self.link(r, "+", lambda: bump(step), size=14).pack(side="right")
            value = self.label(r, f"{self.cfg[key]}{unit}", width=6)
            value.pack(side="right")
            self.link(r, "−", lambda: bump(-step), size=14).pack(side="right")

        heading("APPEARANCE")
        choice("Theme", "theme", ["Dark", "Light", "System"])
        r = row("Accent")
        for name, color in reversed(list(ACCENTS.items())):
            size = self.px(20 if name == self.cfg["accent"] else 12)
            dot = tk.Label(r, image=self.pill(size, size, color, self.c["bg"]), bg=self.c["bg"], bd=0)
            self.click(dot, lambda n=name: self.set("accent", n)).pack(side="right", padx=self.px(6))
        stepper("Opacity", "opacity", 70, 100, 2, "%")
        switch("Always on top", "topmost")
        heading("BACKGROUND")
        switch("Close button hides to tray", "close_to_tray")
        switch("Start hidden in tray", "start_hidden")
        switch("Start with Windows", "startup")
        switch("Notifications", "notify")
        switch("Auto-watch on launch", "watch_on_launch")
        stepper("Check every", "interval", 2, 60, 1, "s")
        stepper("Wait before moving new files", "min_age", 0, 300, 5, "s")
        heading("SORTING")
        switch("Move unknown types to Other", "other")
        switch("Sort into month folders", "by_date")
        switch("Skip hidden dot-files", "skip_hidden")
        choice("If the name already exists", "duplicates", ["Rename", "Skip"])
        frame, ignore = self.entry(row("Never move (e.g. *.psd, keep*)"), self.cfg["ignore"], 24)
        frame.pack(side="right")

        def commit():
            self.cfg["ignore"] = ignore.get()
            self.save()

        self.commit = commit
        heading("DATA")
        r = row("Settings file")

        def reset():
            if link["text"] == "Reset all":
                return link.configure(text="Click again to reset")
            self.set_startup(False)
            total, self.cfg = self.cfg["total"], defaults()
            self.cfg["total"] = total
            self.save()
            self.build()

        link = self.link(r, "Reset all", reset)
        link.pack(side="right")
        self.link(r, "Open folder", lambda: (self.save(), os.startfile(CONFIG.parent))).pack(
            side="right", padx=self.px(16))

    # ---------- settings and actions ----------
    def save(self):
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps(self.cfg, indent=2), encoding="utf-8")
        except OSError as e:
            self.log(f"Could not save settings: {e}")

    def set(self, key, value):
        failed = key == "startup" and value and not self.set_startup(True)
        if key == "startup" and not value:
            self.set_startup(False)
        self.cfg[key] = False if failed else value
        self.save()
        if key in ("opacity", "topmost"):
            self.attributes("-alpha", self.cfg["opacity"] / 100)
            self.attributes("-topmost", self.cfg["topmost"])
        elif key in ("theme", "accent", "duplicates") or failed:
            self.commit()
            top = self.scroll[0].yview()[0]
            self.build()
            self.update_idletasks()
            self.scroll[0].yview_moveto(top)

    def set_startup(self, on):
        if not getattr(sys, "frozen", False):
            if on:
                self.log("Start with Windows only works in the .exe.")
            return False
        import winreg
        path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
                if on:
                    winreg.SetValueEx(key, "FlowClean", 0, winreg.REG_SZ, f'"{SELF}" --tray')
                else:
                    winreg.DeleteValue(key, "FlowClean")
        except OSError:
            return False
        return True

    # ---------- actions ----------
    def run(self, preview=False, manual=True):
        if self.busy:
            return
        self.busy = True
        cfg = json.loads(json.dumps(self.cfg))

        def work():
            try:
                result = organize(cfg, preview)
            except Exception as e:
                result = ([], [str(e)])
            self.q.put(lambda: self.finished(*result, preview, manual))

        threading.Thread(target=work, daemon=True).start()

    def finished(self, done, failed, preview, manual):
        self.busy = False
        for src, dst in done:
            self.log(f"{'Would move' if preview else 'Moved'}: {src.name} → {dst.parent}")
        if done and not preview:
            self.undo_stack.append(done)
            self.cfg["total"] += len(done)
            self.save()
            self.refresh()
            if self.tray and self.cfg["notify"] and self.state() == "withdrawn":
                self.tray.notify(f"Organized {len(done)} file(s)", "FlowClean")
        if manual:
            for name in failed:
                self.log(f"Skipped (in use or unavailable): {name}")
            self.log(f"{'Preview' if preview else 'Done'}: {len(done)} file(s).")

    def undo(self):
        if self.busy or not self.undo_stack:
            return self.log("Nothing to undo right now.")
        if self.watching:
            self.toggle_watch()
        count = 0
        for src, dst in self.undo_stack.pop():
            try:
                if not src.exists():
                    move(dst, src)
                    count += 1
            except OSError:
                self.log(f"Could not restore {src.name}")
        self.log(f"Restored {count} file(s). Auto-Watch is off.")

    def toggle_watch(self):
        self.watching, self.next_run = not self.watching, 0
        self.refresh()

    def poll(self):
        self.after(250, self.poll)
        while not self.q.empty():
            self.q.get()()
        if self.watching and not self.busy and time.monotonic() >= self.next_run:
            self.next_run = time.monotonic() + self.cfg["interval"]
            self.run(manual=False)

    def show(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def on_close(self):
        self.commit()
        if self.tray and self.cfg["close_to_tray"]:
            self.withdraw()
        else:
            self.quit_app()

    def quit_app(self):
        self.commit()
        self.watching = False
        if self.state() == "normal":
            self.cfg["geometry"] = f"{round(self.winfo_width() / self.scale)}x{round(self.winfo_height() / self.scale)}"
        self.save()
        if self.tray:
            self.tray.stop()
        self.destroy()


if __name__ == "__main__":
    if os.name == "nt":
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        mutex = kernel.CreateMutexW(None, False, "FlowCleanSingleInstance")
        if ctypes.get_last_error() == 183:
            ctypes.windll.user32.MessageBoxW(0, "FlowClean is already running. Check the system tray.", "FlowClean", 0)
            sys.exit()
    App().mainloop()
