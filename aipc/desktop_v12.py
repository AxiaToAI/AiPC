"""AiPC Studio: local operator desktop. Opening a window never starts an agent.

No capture hooks, simulated input, IDE discovery, or network calls are made here.
The optional connection only initializes an MCP stdio child and reads its catalog.
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import queue
import sys
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from . import __version__, i18n

PROFILES = (
    "compact",
    "minimal",
    "browser",
    "workspace",
    "developer",
    "semantic",
    "vision",
    "diagnostics",
    "full",
)
PAGES = ("overview", "catalog", "diagnostics", "activity", "settings")
TITLES = {
    "overview": "desktop.overview",
    "catalog": "tui.catalog",
    "diagnostics": "menu.doctor",
    "activity": "desktop.activity",
    "settings": "title.setup",
}
DESCRIPTIONS = {
    "overview": "overview_desc",
    "catalog": "catalog_desc",
    "diagnostics": "diag_desc",
    "activity": "activity_desc",
    "settings": "settings_desc",
}

DARK = {
    "bg": "#151719",
    "rail": "#222627",
    "surface": "#252a2c",
    "card": "#293430",
    "high": "#394641",
    "line": "#454e4b",
    "text": "#f1f3ee",
    "muted": "#b8c2bc",
    "green": "#c6e4aa",
    "on": "#20331d",
    "quiet": "#94a299",
    "art": "#527460",
    "warn": "#f1c987",
    "field": "#202426",
}
LIGHT = {
    "bg": "#f0f2f1",
    "rail": "#e5e9e7",
    "surface": "#fcfdf9",
    "card": "#e0eae4",
    "high": "#c8dcca",
    "line": "#adbfaf",
    "text": "#18271e",
    "muted": "#425d4b",
    "green": "#325e3c",
    "on": "#ffffff",
    "quiet": "#526c5b",
    "art": "#b6d2c0",
    "warn": "#89561a",
    "field": "#ffffff",
}


@dataclass(frozen=True)
class Tool:
    name: str
    category: str
    access: str
    args: tuple[str, ...]
    description: str


def load_tools(path: Path | None = None) -> tuple[Tool, ...]:
    p = path or Path(__file__).with_name("tools.json")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return ()
    rows = data.get("tools", []) if isinstance(data, dict) else []
    if not isinstance(rows, list):
        return ()

    def field(row, key):
        value = row.get(key, "")
        return (
            "".join(c for c in value if c.isprintable())
            if isinstance(value, str)
            else ""
        )

    return tuple(
        Tool(
            field(r, "name"),
            field(r, "category"),
            field(r, "risk"),
            tuple(a for a in r.get("args", []) if isinstance(a, str)),
            field(r, "description"),
        )
        for r in rows
        if isinstance(r, dict)
        and isinstance(r.get("args", []), list)
        and field(r, "name")
    )


def filter_tools(tools, text="", category=""):
    words = str(text).casefold().split()
    if not words:
        return [t for t in tools if not category or t.category == category]
    result = []
    for t in tools:
        if category and t.category != category:
            continue
        body = " ".join((t.name, t.category, t.description, *t.args)).casefold()
        if all(w in body for w in words):
            result.append(t)
    return result


def preferences(cfg):
    ui = cfg.get("ui") or {}
    if not isinstance(ui, dict):
        ui = {}
    profile = ui.get("desktop_profile", "compact")
    theme = ui.get("desktop_theme", "dark")
    lang = cfg.get("language") or "en"
    if lang == "en" and cfg.get("lang"):
        lang = cfg["lang"]
    lang = i18n.normalize_language(lang)
    return (
        lang,
        (profile if profile in PROFILES else "compact"),
        ("light" if theme == "light" else "dark"),
    )


def apply_preferences(cfg, lang, profile, theme):
    if (
        lang not in dict(i18n.available_languages())
        or profile not in PROFILES
        or theme not in ("light", "dark")
    ):
        raise ValueError("Unsupported preference")
    updated = dict(cfg)
    existing_ui = cfg.get("ui")
    ui = dict(existing_ui) if isinstance(existing_ui, dict) else {}
    ui.update(desktop_theme=theme, desktop_profile=profile)
    updated["ui"] = ui
    updated["language"] = lang
    updated.pop("lang", None)
    return updated


def mcp_command(profile):
    if profile not in PROFILES:
        raise ValueError("Unsupported profile")
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        # Companion is delivered by the release build; never search PATH.
        sidecar = exe.with_name("AiPC-Core.exe")
        if not sidecar.is_file():
            raise FileNotFoundError("AiPC-Core.exe is missing from this installation")
        return str(sidecar), ["mcp", "--profile", profile]
    return sys.executable, ["-m", "aipc", "mcp", "--profile", profile]


class Connection:
    """One GUI-owned MCP child; never attaches to or kills a foreign process."""

    def __init__(self):
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.worker = None

    def connect(self, profile):
        if self.worker and self.worker.is_alive():
            return False
        self.stop.clear()
        self.worker = threading.Thread(target=self._run, args=(profile,), daemon=True)
        self.worker.start()
        return True

    def disconnect(self):
        self.stop.set()

    def _run(self, profile):
        try:
            import asyncio
            asyncio.run(self._session(profile))
        except Exception as error:  # noqa: BLE001 - MCP/transport errors, report only type
            self.events.put(("error", type(error).__name__))
        finally:
            self.events.put(("closed", None))

    async def _session(self, profile):
        import asyncio
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        exe, args = mcp_command(profile)
        # stdio_client's default errlog may be None in a windowed frozen executable.
        with open(os.devnull, "w", encoding="utf-8") as errlog:  # noqa: ASYNC230 - null sink on private worker thread
            async with (
                stdio_client(
                    StdioServerParameters(command=exe, args=args), errlog=errlog
                ) as (r, w),
                ClientSession(r, w) as session,
            ):
                await asyncio.wait_for(session.initialize(), 15)
                page = await asyncio.wait_for(session.list_tools(), 10)
                if not self.stop.is_set():
                    self.events.put(("connected", len(page.tools)))
                while not self.stop.is_set():
                    await asyncio.sleep(0.2)


def local_checks(tools, mode):
    """Bounded diagnostics. Never launch Core, capture, or read IDE/browser state."""
    import platform

    return [
        ("Python", sys.version_info >= (3, 10), platform.python_version()),
        ("MCP SDK", importlib.util.find_spec("mcp") is not None, "mcp"),
        (
            "AiPC · " + __version__,
            bool(tools) and len({t.name for t in tools}) == len(tools),
            str(len(tools)),
        ),
        ("MCP / mode", mode in ("ask", "auto", "read-only"), mode),
        ("OS", True, platform.system() + " " + platform.release()),
    ]


def _chrome(root, dark):
    """Best-effort native title bar + system Mica on supported Windows builds.

    The content is deliberately opaque: no readback or emulated refraction of other
    windows. Windows themes, accessibility settings and compositing may veto Mica.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes as c
        from ctypes import wintypes

        root.update_idletasks()
        user32 = c.windll.user32
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        set_attr = c.windll.dwmapi.DwmSetWindowAttribute
        set_attr.argtypes = [wintypes.HWND, wintypes.DWORD, c.c_void_p, wintypes.DWORD]
        for attr, n in ((20, int(dark)), (33, 2), (38, 2)):
            value = c.c_int(n)
            set_attr(hwnd, attr, c.byref(value), c.sizeof(value))
    except (OSError, ValueError, AttributeError):
        pass


def _mix(a, b, t):
    x = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    y = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(A + (B - A) * t):02x}" for A, B in zip(x, y))


class Desktop:
    def __init__(self, root, *, cfg=None, tools=None):
        import tkinter as tk
        from tkinter import ttk

        from .config import peek_config

        self.tk, self.ttk, self.root = tk, ttk, root
        self.cfg = peek_config() if cfg is None else cfg
        self.lang, self.profile, self.theme = preferences(self.cfg)
        self.tools = load_tools() if tools is None else tuple(tools)
        self.mode = str(self.cfg.get("mode", "ask"))
        self.catalog_category = ""
        self.page = "overview"
        self.active = "idle"
        self.live_count = 0
        self.conn = Connection()
        self.current_profile = None
        self.checks = None
        self.message = ""
        self.check_error = False
        self.narrow = False
        self.resizing = None
        self.closing = False
        root.title("AiPC Studio · SYSIK")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1100, max(560, sw - 64))}x{min(740, max(460, sh - 110))}")
        root.minsize(540, 425)
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self.font = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
        self.mono = "Cascadia Mono" if sys.platform == "win32" else "DejaVu Sans Mono"
        self._shell()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Configure>", self._size, add="+")
        root.bind("<Control-k>", self._jump_tools)
        root.bind("<F5>", lambda e: self.goto(self.page))
        root.bind("<Escape>", lambda e: self.goto("overview"))
        self.root.after(150, self._watch)
        root.after_idle(lambda: _chrome(root, self.theme == "dark"))

    def tr(self, key):
        return i18n.t(key, lang=self.lang)

    def _size(self, e):
        if e.widget != self.root:
            return
        narrow = e.width < 810
        if narrow != self.narrow:
            self.narrow = narrow
            if self.resizing:
                self.root.after_cancel(self.resizing)
            self.resizing = self.root.after(80, self._resize)

    def _resize(self):
        self.resizing = None
        if not self.closing:
            self._shell()

    def _jump_tools(self, e=None):
        self.goto("catalog")
        self.find.focus_set()
        return "break"

    def _frame(self, master, bg=None, **kw):
        return self.tk.Frame(master, bg=self.p[bg or "bg"], **kw)

    def _label(
        self, master, text, *, size=10, fg="text", bg="bg", bold=False, mono=False, **kw
    ):
        return self.tk.Label(
            master,
            text=text,
            anchor="w",
            justify="left",
            fg=self.p[fg],
            bg=self.p[bg],
            font=(self.mono if mono else self.font, size, "bold" if bold else "normal"),
            **kw,
        )

    def _button(self, master, text, cmd, primary=False):
        return self.ttk.Button(
            master,
            text=text,
            command=cmd,
            takefocus=True,
            style="Prime.TButton" if primary else "Soft.TButton",
        )

    def _glass(self, master, tone, radius=14, inset=8):
        """Quiet lens rim around a real native widget container. No screenshots."""
        p = self.p
        outer = self._frame(master)
        cv = self.tk.Canvas(
            outer, bg=master.cget("bg"), bd=0, highlightthickness=0, takefocus=0
        )
        cv.place(x=0, y=0, relwidth=1, relheight=1)
        inner = self._frame(outer, tone)
        inner.pack(fill="both", expand=True, padx=inset, pady=inset)

        def paint(e):
            width, height = e.width - 1, e.height - 1
            if min(width, height) < 8:
                return
            cv.delete("all")
            r = min(radius, width // 4, height // 4)

            def layer(x, y, right, b, rr, fill, edge):
                pts = (
                    x + rr,
                    y,
                    right - rr,
                    y,
                    right,
                    y,
                    right,
                    y + rr,
                    right,
                    b - rr,
                    right,
                    b,
                    right - rr,
                    b,
                    x + rr,
                    b,
                    x,
                    b,
                    x,
                    b - rr,
                    x,
                    y + rr,
                    x,
                    y,
                )
                cv.create_polygon(
                    *pts, fill=fill, outline=edge, width=1, smooth=True, splinesteps=16
                )

            # Three nested physical edges: underside, bevel catching the key light,
            # and the quiet solid interior supporting native text and controls.
            layer(
                1,
                3,
                width,
                height,
                r,
                _mix(p["bg"], "#000000", 0.24),
                _mix(p["bg"], "#000000", 0.28),
            )
            layer(
                1,
                1,
                width - 1,
                height - 3,
                r,
                _mix(p[tone], p["text"], 0.12),
                _mix(p["line"], p["text"], 0.1),
            )
            layer(
                3,
                3,
                width - 3,
                height - 5,
                max(2, r - 2),
                p[tone],
                _mix(p[tone], p["line"], 0.38),
            )
            # Reflected key light on the upper edge; stronger on the left, dissolving at the right.
            end = max(r + 1, width - r - 1)
            length = end - r
            for i in range(10):
                x0 = r + (length * i) // 10
                x1 = r + (length * (i + 1)) // 10
                cv.create_line(
                    x0,
                    1,
                    x1,
                    1,
                    fill=_mix(p["line"], p["text"], 0.32 * (1 - i / 10) ** 2),
                )

        cv.bind("<Configure>", paint)
        return outer, inner

    def _line(self, master, bg="line"):
        return self._frame(master, bg, height=1)

    def _shell(self):
        self.p = DARK if self.theme == "dark" else LIGHT
        p = self.p
        s = self.style
        self.root.configure(bg=p["bg"])
        for ch in self.root.winfo_children():
            if not isinstance(ch, self.tk.Toplevel):
                ch.destroy()
        for style, bg, fg in [
            ("Prime.TButton", p["green"], p["on"]),
            ("Soft.TButton", p["surface"], p["text"]),
        ]:
            s.configure(
                style,
                background=bg,
                foreground=fg,
                padding=(11, 6),
                borderwidth=1,
                bordercolor=p["line"],
                lightcolor=bg,
                darkcolor=bg,
                focuscolor=p["quiet"],
                font=(self.font, 10, "bold"),
            )
            s.map(
                style,
                background=[("pressed", p["high"]), ("active", p["high"])],
                foreground=[("active", p["text"])],
            )
        s.configure(
            "Studio.Treeview",
            fieldbackground=p["surface"],
            background=p["surface"],
            foreground=p["text"],
            rowheight=32,
            borderwidth=0,
            font=(self.font, 10),
            bordercolor=p["surface"],
            lightcolor=p["surface"],
            darkcolor=p["surface"],
        )
        s.map(
            "Studio.Treeview",
            background=[("selected", p["high"])],
            foreground=[("selected", p["text"])],
        )
        s.configure(
            "Studio.Treeview.Heading",
            background=p["rail"],
            foreground=p["muted"],
            padding=(5, 7),
            font=(self.font, 9, "bold"),
            relief="flat",
        )
        for name in ("Studio.TCombobox", "Studio.TEntry"):
            s.configure(
                name,
                padding=6,
                fieldbackground=p["field"],
                background=p["field"],
                foreground=p["text"],
                arrowcolor=p["text"],
                insertcolor=p["text"],
                bordercolor=p["line"],
                lightcolor=p["line"],
                darkcolor=p["line"],
            )
            s.map(
                name,
                fieldbackground=[("readonly", p["field"])],
                foreground=[("readonly", p["text"])],
            )
            s.map(name, bordercolor=[("focus", p["green"])])
        self.root.option_add("*TCombobox*Listbox.background", p["field"])
        self.root.option_add("*TCombobox*Listbox.foreground", p["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", p["high"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", p["text"])
        self.shell = self._frame(self.root)
        self.shell.pack(fill="both", expand=True)
        rail_outer, self.rail = self._glass(self.shell, "rail", radius=23, inset=11)
        rail_outer.pack(
            side="top" if self.narrow else "left",
            fill="x" if self.narrow else "y",
            padx=(14, 0 if not self.narrow else 14),
            pady=(14, 8 if self.narrow else 14),
        )
        if not self.narrow:
            rail_outer.configure(width=204)
            rail_outer.pack_propagate(False)
        brand = self._frame(self.rail, "rail")
        brand.pack(side="left" if self.narrow else "top", fill="x", padx=14, pady=14)
        logo = self.tk.Canvas(
            brand, width=28, height=29, bg=p["rail"], highlightthickness=0, takefocus=0
        )
        logo.pack(side="left", padx=(0, 8))
        for i in range(3):
            logo.create_polygon(
                1 + i * 7,
                23,
                8 + i * 7,
                5,
                12 + i * 7,
                5,
                5 + i * 7,
                23,
                fill=p["green"],
                outline="",
            )
        self._label(brand, "AiPC", size=18, bold=True, bg="rail").pack(side="left")
        self._label(brand, " STUDIO", size=8, fg="muted", bg="rail", mono=True).pack(
            side="left", pady=(5, 0)
        )
        if self.narrow:
            nav = self.ttk.Combobox(
                self.rail,
                style="Studio.TCombobox",
                state="readonly",
                values=[self.tr(TITLES[k]) for k in PAGES],
                width=19,
                takefocus=True,
            )
            nav.current(PAGES.index(self.page))
            nav.pack(side="right", padx=12, pady=8)
            nav.bind("<<ComboboxSelected>>", lambda e: self.goto(PAGES[nav.current()]))
            self.navcombo = nav
        else:
            self._line(self.rail).pack(fill="x", padx=14, pady=(0, 12))
            self.nav = {}
            for i, key in enumerate(PAGES, 1):
                btn = self.tk.Button(
                    self.rail,
                    text=f"{i:02}    " + self.tr(TITLES[key]),
                    anchor="w",
                    relief="flat",
                    bd=0,
                    highlightthickness=1,
                    highlightbackground=p["rail"],
                    highlightcolor=p["green"],
                    font=(self.font, 10),
                    padx=11,
                    pady=9,
                    activebackground=p["high"],
                    activeforeground=p["text"],
                    takefocus=True,
                    command=lambda k=key: self.goto(k),
                )
                btn.pack(fill="x", padx=9, pady=2)
                self.nav[key] = btn
            self._label(
                self.rail,
                "SYSIK   /   " + __version__,
                size=9,
                fg="quiet",
                bg="rail",
                mono=True,
            ).pack(side="bottom", anchor="w", padx=18, pady=16)
        self.body = self._frame(self.shell)
        self.body.pack(
            side="left",
            fill="both",
            expand=True,
            padx=16 if self.narrow else 26,
            pady=(6 if self.narrow else 23, 14),
        )
        self.goto(self.page)

    def goto(self, key):
        self.page = key
        p = self.p
        for ch in self.body.winfo_children():
            ch.destroy()
        if self.narrow:
            self.navcombo.current(PAGES.index(key))
        else:
            for k, btn in self.nav.items():
                btn.configure(
                    bg=p["high" if k == key else "rail"],
                    fg=p["green" if k == key else "muted"],
                )
        top = self._frame(self.body)
        top.pack(fill="x")
        self._label(
            top, "AiPC Studio     /     " + self.tr(TITLES[key]), fg="muted", size=9
        ).pack(side="left")
        self._label(top, "v" + __version__, fg="quiet", size=9, mono=True).pack(
            side="right"
        )
        self._line(self.body).pack(fill="x", pady=(9, 10))
        self._label(
            self.body, self.tr(TITLES[key]), size=22 if self.narrow else 28, bold=True
        ).pack(anchor="w")
        self._label(
            self.body,
            self.tr("desktop." + DESCRIPTIONS[key]),
            fg="muted",
            wraplength=max(
                350, self.root.winfo_width() - (105 if self.narrow else 290)
            ),
        ).pack(anchor="w", pady=(0, 14))
        self.content = self._frame(self.body)
        self.content.pack(fill="both", expand=True)
        getattr(self, "_" + key)()

    def _art(self, canvas):
        """Original parametric glass lamellae; local decorative painting, no sampling."""
        p = self.p
        w = max(1, canvas.winfo_width())
        h = max(1, canvas.winfo_height())
        # Pre-rendered original optical element; no environment or screen sampling.
        # Load once per size / theme. Vector contours remain available in small builds.
        try:
            from PIL import Image, ImageTk

            key = (w, h, self.theme)
            if getattr(canvas, "_art_key", None) == key:
                return
            with Image.open(
                Path(__file__).with_name("art") / ("optic-" + self.theme + ".png")
            ) as src:
                photo = ImageTk.PhotoImage(
                    src.resize((w, h), Image.Resampling.LANCZOS), master=canvas
                )
            canvas.delete("all")
            canvas.create_image(0, 0, image=photo, anchor="nw")
            canvas._art_key = key
            canvas._art_photo = photo
            return
        except (ImportError, OSError, RuntimeError, ValueError):
            pass
        canvas.delete("all")
        cx = w * 0.54
        cy = h * 0.50
        scale = min(w * 0.24, h * 0.40)
        for i in range(19):
            z = (i - 9) / 9
            a = (i / 18) * 0.70 + 0.08
            pts = []
            for j in range(65):
                t = math.pi * 2 * j / 64
                x = math.cos(t) * scale * 1.04
                y = (
                    math.sin(t) * 0.48 + math.sin(2 * t + 0.45 + z * 0.55) * 0.17
                ) * scale
                pts.extend(
                    (
                        cx + x * math.cos(a) - y * math.sin(a) + z * scale * 0.41,
                        cy + x * math.sin(a) + y * math.cos(a) - z * scale * 0.42,
                    )
                )
            canvas.create_polygon(
                *pts,
                fill=_mix(p["card"], p["art"], 0.42 + i * 0.028),
                outline=_mix(
                    p["art"],
                    p["text"],
                    0.16 + 0.53 * ((1 + math.cos(i * 0.74)) / 2) ** 2,
                ),
                width=1,
                joinstyle="round",
            )
            if i in (1, 9, 17):
                canvas.create_line(
                    *pts[14:46],
                    fill=_mix(p["green"], p["text"], 0.44),
                    width=2,
                    smooth=True,
                )

    def _overview(self):
        p = self.p
        hero_outer, hero = self._glass(self.content, "card", radius=23, inset=11)
        hero_outer.pack(fill="x")
        left = self._frame(hero, "card")
        left.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self._label(
            left,
            self.tr("desktop.connection").upper(),
            fg="muted",
            bg="card",
            mono=True,
            size=9,
        ).pack(anchor="w")
        statekey = {
            "connected": "core.running",
            "connecting": "act.start.checking",
            "stopping": "menu.stop",
        }.get(self.active, "core.stopped")
        self._label(
            left,
            self.tr(statekey)[:1].upper() + self.tr(statekey)[1:],
            size=17,
            bold=True,
            bg="card",
            wraplength=275,
        ).pack(anchor="w", pady=(4, 4))
        self._label(
            left,
            "MCP / stdio    ·    " + (self.current_profile or self.profile),
            fg="muted",
            bg="card",
            mono=True,
            size=9,
        ).pack(anchor="w")
        controls = self._frame(left, "card")
        controls.pack(anchor="w", pady=(12, 0))
        enabled = self.active == "idle"
        button = self._button(
            controls,
            self.tr("menu.run" if enabled else "menu.stop"),
            self.connect if enabled else self.disconnect,
            enabled,
        )
        button.pack(side="left")
        if self.active in ("connecting", "stopping"):
            button.state(["disabled"])
        if not self.narrow:
            cv = self.tk.Canvas(
                hero,
                width=215,
                height=132,
                highlightthickness=0,
                bg=p["card"],
                takefocus=0,
            )
            cv.pack(side="right", fill="y", padx=(0, 12))
            cv.bind("<Configure>", lambda e: self._art(cv))
        spec_outer, specs = self._glass(self.content, "surface", radius=15, inset=6)
        spec_outer.pack(fill="x", pady=(12, 4))
        for i, (name, val) in enumerate(
            (
                (self.tr("tui.catalog"), str(len(self.tools))),
                (self.tr("desktop.profile"), self.profile),
                (self.tr("desktop.consent"), self.mode),
            )
        ):
            specs.grid_columnconfigure(i, weight=1, uniform="spec")
            cell = self._frame(specs, "surface")
            cell.grid(row=0, column=i, sticky="nsew")
            if i:
                self._frame(cell, "line", width=1).pack(
                    side="left", fill="y", pady=6, padx=(0, 3)
                )
            self._label(cell, name, bg="surface", fg="muted", size=9).pack(
                anchor="w", padx=9, pady=(6, 0)
            )
            self._label(cell, val, bg="surface", bold=True, size=13).pack(
                anchor="w", padx=9, pady=(0, 7)
            )
        if self.message:
            self._label(
                self.content,
                self.message,
                fg="warn" if self.check_error else "muted",
                wraplength=410,
            ).pack(anchor="w", pady=(2, 0))
        row = self._frame(self.content)
        row.pack(fill="x", pady=(9, 3))
        self._label(row, self.tr("desktop.category"), bold=True).pack(side="left")
        self._button(
            row, self.tr("desktop.inspect") + "  →", lambda: self.open_category("")
        ).pack(side="right")
        if not self.narrow:
            count = Counter(tool.category for tool in self.tools)
            for i, (category, total) in enumerate(count.most_common(3), 1):
                self._line(self.content).pack(fill="x")
                line = self._frame(self.content)
                line.pack(fill="x", pady=2)
                self._label(line, f"{i:02}", size=8, fg="quiet", mono=True).pack(
                    side="left", padx=(1, 12)
                )
                # Native focusable action, not an ornamental painted text link.
                button = self.tk.Button(
                    line,
                    text=category,
                    anchor="w",
                    background=p["bg"],
                    foreground=p["text"],
                    activebackground=p["high"],
                    activeforeground=p["text"],
                    highlightbackground=p["bg"],
                    highlightcolor=p["green"],
                    highlightthickness=1,
                    bd=0,
                    relief="flat",
                    takefocus=True,
                    padx=2,
                    pady=3,
                    font=(self.font, 10),
                    command=lambda c=category: self.open_category(c),
                )
                button.pack(side="left", fill="x", expand=True)
                self._label(
                    line, i18n.tools_word(total, self.lang) + "   ↗", size=9, fg="muted"
                ).pack(side="right", padx=3)

    def open_category(self, category):
        self.catalog_category = category
        self.goto("catalog")

    def connect(self):
        if self.active != "idle":
            return
        self.message = ""
        self.current_profile = self.profile
        self.active = "connecting"
        self.conn.connect(self.profile)
        self.goto("overview")

    def disconnect(self):
        from tkinter import messagebox

        if self.active != "connected" or not messagebox.askyesno(
            "AiPC", self.tr("desktop.stop_confirm"), parent=self.root
        ):
            return
        self.active = "stopping"
        self.conn.disconnect()
        self.goto("overview")

    def _watch(self):
        changed = False
        while True:
            try:
                event, val = self.conn.events.get_nowait()
            except queue.Empty:
                break
            if event == "connected":
                self.active = "connected"
                self.live_count = val
                self.message = i18n.tools_word(val, self.lang)
                self.check_error = False
            elif event == "closed":
                self.active = "idle"
                self.live_count = 0
                self.current_profile = None
            else:
                self.check_error = True
                self.message = self.tr("act.error") + ": " + str(val)
            changed = True
        if self.closing:
            if not self.conn.worker or not self.conn.worker.is_alive():
                self.root.destroy()
                return
        elif changed and self.page == "overview":
            self.goto("overview")
        self.root.after(150, self._watch)

    def close(self):
        if self.closing:
            return
        self.closing = True
        self.conn.disconnect()
        if self.conn.worker and self.conn.worker.is_alive():
            self.root.withdraw()
        else:
            self.root.destroy()

    def _tree(self, parent, cols, headings, widths, *, height=8):
        box = self._frame(
            parent, "surface", highlightthickness=1, highlightbackground=self.p["line"]
        )
        box.pack(fill="both", expand=True)
        tv = self.ttk.Treeview(
            box,
            show="headings",
            columns=cols,
            selectmode="browse",
            height=height,
            style="Studio.Treeview",
            takefocus=True,
        )
        vs = self.ttk.Scrollbar(box, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        for c, title, w in zip(cols, headings, widths):
            tv.heading(c, text=title, anchor="w")
            tv.column(c, width=w, minwidth=min(w, 45), stretch=True, anchor="w")
        return tv

    def _catalog(self):
        rows = self.tools
        hdr = self._frame(self.content)
        hdr.pack(fill="x", pady=(0, 8))
        self._label(hdr, self.tr("tui.search"), fg="muted").pack(
            side="left", padx=(0, 6)
        )
        q = self.tk.StringVar()
        find = self.ttk.Entry(hdr, textvariable=q, style="Studio.TEntry", width=15)
        find.pack(side="left", expand=True, fill="x")
        self.find = find
        cats = sorted({t.category for t in rows})
        labels = [self.tr("desktop.all"), *cats]
        cb = self.ttk.Combobox(
            hdr,
            values=labels,
            width=15,
            style="Studio.TCombobox",
            state="readonly",
            takefocus=True,
        )
        cb.current(
            labels.index(self.catalog_category) if self.catalog_category in cats else 0
        )
        cb.pack(side="right", padx=(8, 0))
        detail = self._frame(
            self.content,
            "surface",
            highlightthickness=1,
            highlightbackground=self.p["line"],
        )
        detail.pack(side="bottom", fill="x", pady=(7, 0))
        name = self._label(
            detail,
            self.tr("desktop.no_result"),
            bg="surface",
            bold=True,
            size=11,
            mono=True,
        )
        name.pack(anchor="w", padx=10, pady=(5, 0))
        description = self._label(
            detail,
            "",
            bg="surface",
            fg="muted",
            size=9,
            wraplength=max(
                340, self.root.winfo_width() - (100 if self.narrow else 310)
            ),
        )
        description.pack(fill="x", padx=10, pady=(1, 5))
        tv = self._tree(
            self.content,
            ("name", "category", "access"),
            ("MCP", self.tr("desktop.category"), self.tr("desktop.access")),
            (190, 125, 75),
        )
        self.catalog_tree = tv
        records = {t.name: t for t in rows}

        def show(e=None):
            selection = tv.selection()
            t = records.get(selection[0]) if selection else None
            name.configure(
                text=(t.name + "(" + ", ".join(t.args) + ")")
                if t
                else self.tr("tui.no_matches"),
                wraplength=max(
                    335, self.root.winfo_width() - (100 if self.narrow else 310)
                ),
            )
            description.configure(text=t.description if t else "")

        def filter_rows(*_):
            selected = tv.selection()
            tv.delete(*tv.get_children())
            category = cb.get() if cb.current() > 0 else ""
            self.catalog_category = category
            visible = filter_tools(rows, q.get(), category)
            for t in visible:
                tv.insert("", "end", iid=t.name, values=(t.name, t.category, t.access))
            if visible:
                current = (
                    selected[0]
                    if selected and tv.exists(selected[0])
                    else visible[0].name
                )
                tv.selection_set(current)
                tv.focus(current)
            show()

        cb.bind("<<ComboboxSelected>>", filter_rows)
        q.trace_add("write", filter_rows)
        tv.bind("<<TreeviewSelect>>", show)
        filter_rows()

    def _diagnostics(self):
        bar = self._frame(self.content)
        bar.pack(fill="x", pady=(0, 10))
        self._button(bar, self.tr("desktop.check"), self._check, True).pack(side="left")
        table = self._tree(
            self.content,
            ("name", "state", "value"),
            (
                self.tr("desktop.environment"),
                self.tr("act.status.title"),
                self.tr("desktop.value"),
            ),
            (160, 60, 130),
        )
        for name, ok, val in self.checks or []:
            table.insert(
                "",
                "end",
                values=(name, self.tr("desktop.ok" if ok else "desktop.issue"), val),
            )

    def _check(self):
        self.checks = local_checks(self.tools, self.mode)
        self.goto("diagnostics")

    def _activity(self):
        from .audit import tail_events

        top = self._frame(self.content)
        top.pack(fill="x", pady=(0, 8))
        self._button(
            top, self.tr("desktop.refresh"), lambda: self.goto("activity")
        ).pack(side="right")
        log = tail_events(60)
        self._label(
            top, self.tr("desktop.recent" if log else "desktop.no_events"), fg="muted"
        ).pack(side="left")
        tv = self._tree(
            self.content,
            ("ts", "tool", "result"),
            (self.tr("desktop.time"), "MCP", self.tr("act.status.title")),
            (145, 170, 75),
        )
        for e in reversed(log):
            tv.insert(
                "",
                "end",
                values=(
                    e["ts"][:19].replace("T", " "),
                    e["tool"],
                    self.tr("desktop.ok" if e["ok"] else "desktop.issue"),
                ),
            )

    def _settings(self):
        p = self.p
        frame = self._frame(
            self.content, "surface", highlightthickness=1, highlightbackground=p["line"]
        )
        frame.pack(fill="x")
        frame.columnconfigure(1, weight=1)
        native = i18n.available_languages()
        codes = [e[0] for e in native]
        names = [e[1] for e in native]

        def row(index, title, values, current):
            self._label(frame, title, bg="surface").grid(
                row=index, column=0, sticky="w", padx=13, pady=8
            )
            box = self.ttk.Combobox(
                frame,
                state="readonly",
                style="Studio.TCombobox",
                values=values,
                width=20,
                takefocus=True,
            )
            box.current(current)
            box.grid(row=index, column=1, sticky="ew", padx=13, pady=6)
            return box

        lng = row(0, self.tr("title.lang"), names, codes.index(self.lang))
        pr = row(1, self.tr("desktop.profile"), PROFILES, PROFILES.index(self.profile))
        theme = row(
            2,
            self.tr("title.theme"),
            (self.tr("desktop.dark"), self.tr("desktop.light")),
            0 if self.theme == "dark" else 1,
        )
        self._label(
            self.content,
            self.tr("desktop.profile_hint"),
            fg="muted",
            size=9,
            wraplength=430,
        ).pack(anchor="w", pady=(8, 0))

        def save():
            from tkinter import messagebox

            from .config import load_config, peek_config, save_config

            code = codes[lng.current()]
            profile = PROFILES[pr.current()]
            appearance = "dark" if theme.current() == 0 else "light"
            try:
                cfg = apply_preferences(load_config(), code, profile, appearance)
                save_config(cfg)
                if preferences(peek_config()) != (code, profile, appearance):
                    raise OSError("Settings not saved")
            except (OSError, ValueError, TypeError) as err:
                messagebox.showerror(
                    "AiPC",
                    self.tr("act.error") + ": " + type(err).__name__,
                    parent=self.root,
                )
                return
            self.cfg = cfg
            self.lang, self.profile, self.theme = preferences(cfg)
            self.message = self.tr("desktop.saved")
            self.check_error = False
            self._shell()
            _chrome(self.root, self.theme == "dark")
            self._label(self.content, self.message, fg="green").pack(anchor="w", pady=4)

        self._button(self.content, self.tr("desktop.save"), save, True).pack(
            anchor="w", pady=(12, 0)
        )


def main():
    if sys.platform == "win32":
        try:
            import ctypes as c

            c.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
    if sys.platform == "win32":
        from .desktop_glass import run as _run_glass

        if _run_glass():
            return 0
    # Keep Tk available to the fallback, not on the native WebView2 cold path.
    import tkinter as tk
    root = tk.Tk()
    Desktop(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
