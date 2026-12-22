"""Offline WebView2 presentation. The bridge cannot invoke catalog tools or arbitrary commands."""

from __future__ import annotations

import base64
import hmac
import json
import queue
import re
import secrets
import sys
import threading
from pathlib import Path

from . import __version__, i18n, desktop_adapters
from .desktop_v12 import (
    PROFILES,
    Connection,
    apply_preferences,
    load_tools,
    local_checks,
    preferences,
)


_SHELL_MARKERS = re.compile(r"@@(?:POSTER_(?:HOME|CATALOG|DIAGNOSTICS|ACTIVITY|SETTINGS)|CSS|MATERIAL|JS|NONCE|DATA)@@")


def assemble(view, ticket):
    root = Path(__file__).with_name("art")
    nonce = secrets.token_urlsafe(24)
    boot = (
        json.dumps({"view": view, "ticket": ticket}, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    shell = (root / "studio-shell.html").read_text(encoding="utf-8")
    # Replace fixed markers on the small original shell, not repeatedly on a
    # half-megabyte string with already embedded posters. Substitution does not
    # interpret marker-like text in the inserted, escaped user-facing data.
    values = {"@@CSS@@": (root / "kaplya.css").read_text(encoding="utf-8"),
              "@@MATERIAL@@": (root / "studio-material.css").read_text(encoding="utf-8")
                + "\n" + (root / "studio-adapters.css").read_text(encoding="utf-8"),
              "@@JS@@": (root / "studio-ui.js").read_text(encoding="utf-8").replace(
                "/* @@ADAPTIVE_JS@@ */", (root / "studio-adapters.js").read_text(encoding="utf-8")),
              "@@NONCE@@": nonce, "@@DATA@@": boot}
    # Only these five bundled resources; never use paths from the view.
    for name in ("home", "catalog", "diagnostics", "activity", "settings"):
        webp = (root / f"poster-{name}.webp").read_bytes()
        values[f"@@POSTER_{name.upper()}@@"] = "data:image/webp;base64," + base64.b64encode(webp).decode("ascii")
    return _SHELL_MARKERS.sub(lambda match: values[match.group()], shell)


def profile_index(tools):
    """Release metadata only; never import/launch the worker to draw its catalog."""
    names = {tool.name for tool in tools}
    try:
        resource = Path(__file__).with_name("art") / "studio-profiles.json"
        index = json.loads(resource.read_text(encoding="utf-8"))
        if set(index) != set(PROFILES) or set(index["full"]) != names:
            return {}
        if any(
            not isinstance(group, list) or not set(group) <= names
            for group in index.values()
        ):
            return {}
    except (OSError, ValueError, TypeError):
        return {}
    return index


class Bridge:
    """Methods without an underscore are the entire public JS interface."""

    def __init__(self, cfg=None):
        from .config import peek_config

        self._cfg = peek_config() if cfg is None else cfg
        self._ticket = secrets.token_urlsafe(32)
        self._window = None
        self._guarded = False
        self._conn = Connection()
        self._catalog_stop = threading.Event()
        self._tools = load_tools()
        self._profile_index = profile_index(self._tools)
        self._state = "idle"
        self._error = ""
        self._count = 0
        self._active_profile = None
        self._lock = threading.RLock()

    def _prefs(self):
        lang, profile, theme = preferences(self._cfg)
        ui = self._cfg.get("ui")
        if not isinstance(ui, dict) or "desktop_theme" not in ui:
            theme = "light"
        return lang, profile, theme

    def _view(self):
        lang, profile, theme = self._prefs()
        return {
            "lang": lang,
            "version": __version__,
            "rtl": i18n.is_rtl(lang),
            "profileTools": self._profile_index,
            "mode": self._cfg.get("mode")
            if self._cfg.get("mode") in ("ask", "auto", "read-only")
            else "ask",
            "profile": profile,
            "theme": theme,
            "languages": i18n.available_languages(),
            "profiles": PROFILES,
            "strings": dict(i18n.catalog(lang)),
            "adaptive": desktop_adapters.bootstrap(self._cfg, lang),
            "tools": [
                (x.name, x.category, x.access, x.args, x.description)
                for x in self._tools
            ],
        }

    def _auth(self, ticket):
        if (
            not self._guarded
            or not isinstance(ticket, str)
            or len(ticket) > 100
            or not hmac.compare_digest(self._ticket, ticket)
        ):
            raise PermissionError("Local view is not available")

    def _maximized(self):
        # The guarded WinForms handler runs on the UI thread. Consult the real
        # form so changes made via Windows (Win+Up, restore) never go stale.
        state = getattr(getattr(self._window, "native", None), "WindowState", None)
        return str(state).rsplit(".", 1)[-1] == "Maximized"

    def _status(self):
        with self._lock:
            while True:
                try:
                    event, value = self._conn.events.get_nowait()
                except queue.Empty:
                    break
                if event == "error":
                    self._error = str(value)[:80]
                elif event == "connected":
                    self._count = value
                    self._state = "connected"
                elif event == "closed":
                    self._count = 0
                    self._active_profile = None
                    self._state = "idle"
            return {
                "state": self._state,
                "count": self._count,
                "error": self._error,
                "profile": self._active_profile,
                "maximized": self._maximized(),
            }

    def status(self, ticket):
        self._auth(ticket)
        return self._status()

    def connect_local(self, ticket):
        self._auth(ticket)
        with self._lock:
            if self._status()["state"] != "idle":
                return self._status()
            lang, profile, _ = self._prefs()
            if not self._window.create_confirmation_dialog(
                "AiPC Studio",
                i18n.t(
                    "desktop.connect_confirm",
                    i18n.t("desktop.connection", lang=lang),
                    lang=lang,
                )
                + " · "
                + profile,
            ):
                return self._status()
            self._state = "connecting"
            self._error = ""
            if self._conn.connect(profile):
                self._active_profile = profile
            else:
                self._state = "idle"
            return self._status()

    def disconnect_local(self, ticket):
        self._auth(ticket)
        with self._lock:
            if self._status()["state"] != "connected":
                return self._status()
            if self._window.create_confirmation_dialog(
                "AiPC Studio", i18n.t("desktop.stop_confirm", lang=self._prefs()[0])
            ):
                self._state = "stopping"
                self._conn.disconnect()
            return self._status()

    def save_preferences(self, ticket, lang, profile, theme):
        from .config import load_config, peek_config, save_config

        self._auth(ticket)
        if any(not isinstance(v, str) or len(v) > 32 for v in (lang, profile, theme)):
            raise ValueError("Invalid setting")
        with self._lock:
            val = apply_preferences(load_config(), lang, profile, theme)
            save_config(val)
            cfg = peek_config()
            if preferences(cfg) != (lang, profile, theme):
                raise OSError("Settings did not persist")
            self._cfg = cfg
            return self._view()

    def adapter_search(self, ticket, kind, query, offset):
        self._auth(ticket)
        return desktop_adapters.rows(kind, query, offset)

    def adapter_preview(self, ticket, model, client):
        self._auth(ticket)
        return desktop_adapters.details(model, client, self._prefs()[1])

    def adapter_save(self, ticket, model, client):
        from .config import load_config, peek_config, save_config
        self._auth(ticket)
        with self._lock:
            val = desktop_adapters.merged_config(load_config(), model, client)
            save_config(val)
            self._cfg = peek_config()
            if desktop_adapters.prefs(self._cfg) != (model, client):
                raise OSError("Selection did not persist")
            return desktop_adapters.bootstrap(self._cfg, self._prefs()[0])

    def adapter_updates(self, ticket, action):
        self._auth(ticket)
        return desktop_adapters.updates(action)

    def checks(self, ticket):
        self._auth(ticket)
        return local_checks(self._tools, str(self._cfg.get("mode", "ask")))

    def activity(self, ticket):
        self._auth(ticket)
        from .audit import tail_events

        return [
            (x["ts"][:19].replace("T", " "), x["tool"], x["ok"])
            for x in reversed(tail_events(60))
        ]

    def minimize(self, ticket):
        self._auth(ticket)
        self._window.minimize()

    def toggle_maximize(self, ticket):
        self._auth(ticket)
        if self._maximized():
            self._window.restore()
        else:
            self._window.maximize()
        return self._maximized()

    def toggle_pin(self, ticket):
        self._auth(ticket)
        self._window.on_top = not bool(self._window.on_top)
        return self._window.on_top

    def close(self, ticket):
        self._auth(ticket)
        self._window.destroy()

    def _catalog_loop(self):
        # Only the actual open app owns this daemon; no tray service or
        # persistent scheduled task. Public refresh remains opt-in and TTL-limited.
        while not self._catalog_stop.is_set():
            try:
                desktop_adapters.on_start()
            except (OSError, ValueError, RuntimeError):
                pass
            if self._catalog_stop.wait(3600):
                break

    def _shutdown(self):
        self._catalog_stop.set()
        self._guarded = False
        self._conn.disconnect()
        if self._conn.worker:
            self._conn.worker.join(3)


def allow_navigation(uri):
    """NavigateToString's sole document is about:blank. Never load a URL or file."""
    return str(uri).lower() == "about:blank"


class InitialDocument:
    """NavigationStarting may identify NavigateToString by the serialized HTML URI.

    Only this exact locally rendered document may be loaded, once, and only by
    the non-user-initiated initial navigation. A message *source* is never
    authenticated by this helper: the committed origin must still be about:blank.
    """

    def __init__(self, html):
        self._data = base64.b64encode(html.encode("utf-8")).decode("ascii")

    def allow(self, uri, *, user_initiated=False, redirected=False):
        if user_initiated or redirected or not self._data or not isinstance(uri, str):
            return False
        # Some runtime versions report about:blank instead; both represent a
        # single admission, not a permanent allowance for initiating pages.
        if not allow_navigation(uri):
            metadata, sep, payload = uri.partition(",")
            if (
                not sep
                or metadata.lower()
                not in (
                    "data:text/html;base64",
                    "data:text/html;charset=utf-8;base64",
                )
                or len(payload) != len(self._data)
                or not payload.isascii()
                or not hmac.compare_digest(payload, self._data)
            ):
                return False
        self._data = None
        return True


# Fixed WebView2 message contract. No pywebview-generated function wrappers,
# dynamic JS evaluation, paths, URLs, external navigation, or executable commands.
_METHODS = {
    "status": 0,
    "checks": 0,
    "adapter_search": 3,
    "adapter_preview": 2,
    "adapter_save": 2,
    "adapter_updates": 1,
    "activity": 0,
    "connect_local": 0,
    "disconnect_local": 0,
    "save_preferences": 3,
    "toggle_pin": 0,
    "minimize": 0,
    "toggle_maximize": 0,
    "close": 0,
}


# Curated model identifiers can exceed 32 characters. Keep every other
# contract's original parameter ceiling and cap the whole packet at 1024.
_ADAPTER_LIMITS = {"adapter_search": (7,96,6), "adapter_preview": (128,128),
                   "adapter_save": (128,128), "adapter_updates": (8,)}


def dispatch_message(bridge, raw, source):
    if not allow_navigation(source) or not isinstance(raw, str) or len(raw) > 1024:
        return None
    try:
        msg = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(msg, dict) or set(msg) != {
        "type",
        "id",
        "method",
        "args",
        "ticket",
    }:
        return None
    method = msg["method"]
    rid = msg["id"]
    args = msg["args"]
    if (
        msg["type"] != "aipc-v1"
        or type(rid) is not int
        or not 0 <= rid <= 2147483647
        or not isinstance(method, str)
        or method not in _METHODS
        or not isinstance(args, list)
        or len(args) != _METHODS[method]
        or any(not isinstance(a, str) or len(a) > cap for a,cap in zip(args, _ADAPTER_LIMITS.get(method,(32,)*len(args))))
    ):
        return None
    try:
        result = getattr(bridge, method)(msg["ticket"], *args)
    except (OSError, ValueError, TypeError, RuntimeError) as err:
        return {"type": "aipc-v1", "id": rid, "error": type(err).__name__}
    return {"type": "aipc-v1", "id": rid, "result": result}


def run():
    """Returns False when this computer cannot provide the hardened WebView2 UI."""
    if sys.platform != "win32":
        return False
    try:
        import webview
    except ImportError:
        return False
    bridge = Bridge()
    # Fixed built-in markup and inline fonts/icons. No localhost web server.
    html = assemble(bridge._view(), bridge._ticket)
    for key, value in {
        "ALLOW_DOWNLOADS": False,
        "ALLOW_FILE_URLS": False,
        "OPEN_EXTERNAL_LINKS_IN_BROWSER": False,
        "OPEN_DEVTOOLS_IN_DEBUG": False,
        "SHOW_DEFAULT_MENUS": False,
        "REMOTE_DEBUGGING_PORT": None,
    }.items():
        if key in webview.settings:
            webview.settings[key] = value
    window = webview.create_window(
        "AiPC Studio",
        html=html,
        js_api=None,
        width=1180,
        height=780,
        min_size=(620, 490),
        resizable=True,
        frameless=True,
        easy_drag=False,
        shadow=True,
        transparent=True,
        text_select=True,
        background_color="#e6e5e0",
    )
    bridge._window = window
    initial_document = InitialDocument(html)

    def install_guard():
        # pywebview 6.x Windows exposes the native WebView2 control before Show.
        try:
            control = window.native.webview

            def block_nav(sender, args):
                if not initial_document.allow(
                    str(args.Uri),
                    user_initiated=bool(args.IsUserInitiated),
                    redirected=bool(args.IsRedirected),
                ):
                    args.Cancel = True

            control.NavigationStarting += block_nav
            original = window.native.browser.on_script_notify

            def restricted_message(sender, event):
                raw = str(event.get_WebMessageAsJson())
                source = str(event.Source)
                if not allow_navigation(source):
                    return
                # The stock drag region emits only this private, window-local message.
                if raw.startswith("[") and len(raw) <= 256:
                    try:
                        msg = json.loads(raw)
                        if (
                            isinstance(msg, list)
                            and len(msg) == 3
                            and msg[0] == "pywebviewMoveWindow"
                        ):
                            xy = json.loads(msg[1])
                            if (
                                isinstance(xy, list)
                                and len(xy) == 2
                                and all(
                                    type(n) in (int, float) and -100000 <= n <= 100000
                                    for n in xy
                                )
                            ):
                                original(sender, event)
                    except (ValueError, TypeError):
                        pass
                    return
                result = dispatch_message(bridge, raw, source)
                if (
                    result
                    and result.get("id") is not None
                    and not window.events.closed.is_set()
                ):
                    control.CoreWebView2.PostWebMessageAsJson(
                        json.dumps(result, ensure_ascii=True)
                    )

            control.WebMessageReceived -= original
            control.WebMessageReceived += restricted_message
            bridge._local_message_handler = restricted_message

            # Retain handler for the lifetime of the .NET event subscription.
            bridge._nav_guard = block_nav
            bridge._guarded = True
            threading.Thread(target=bridge._catalog_loop, name="AiPC catalog clock", daemon=True).start()
            # Geometry is local-only, independent of the authenticated JS bridge.
            from .window_shape import install as install_window_corners
            bridge._window_corners = install_window_corners(window.native)
        except (AttributeError, TypeError, RuntimeError):
            # Never grant a privileged bridge to a renderer lacking native isolation.
            bridge._guarded = False
            threading.Thread(target=window.destroy, daemon=True).start()

    window.events.before_show += install_guard
    window.events.closed += bridge._shutdown
    try:
        webview.start(
            gui="edgechromium", debug=False, private_mode=True, http_server=False
        )
    except (ImportError, OSError, RuntimeError, webview.errors.WebViewException):
        return False
    # closed clears the live permission, so remember whether the guard ever succeeded.
    return hasattr(bridge, "_nav_guard")
