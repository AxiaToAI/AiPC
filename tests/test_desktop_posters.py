"""The offline, authenticated WebView2 entry owns a fixed set of small static pictures."""
import base64
import hashlib
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path

from PIL import Image

from aipc import i18n
from aipc.desktop_glass import Bridge, assemble

ART = Path(__file__).parents[1] / "aipc" / "art"
SIZES = dict(home=(930,504), catalog=(776,354), diagnostics=(776,354),
             activity=(776,354), settings=(776,354))


def test_five_offline_pictures_are_the_exact_transparent_packaged_derivatives():
    class Pictures(HTMLParser):
        def __init__(self):
            super().__init__()
            self.items = {}
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag != "img" or "data-poster" not in a:
                return
            name = a["data-poster"]
            assert name not in self.items
            assert a["alt"] == "" and a["aria-hidden"] == "true" and a["draggable"] == "false"
            prefix, payload = a["src"].split(",", 1)
            assert prefix == "data:image/webp;base64"
            raw = base64.b64decode(payload, validate=True)
            assert raw == (ART / ("poster-" + name + ".webp")).read_bytes()
            with Image.open(BytesIO(raw)) as im:
                assert im.format == "WEBP" and im.mode == "RGBA"
                assert (int(a["width"]), int(a["height"])) == im.size == SIZES[name]
                assert im.getchannel("A").getextrema() == (0,255)
            self.items[name] = hashlib.sha256(raw).digest()

    b = Bridge({})
    page = assemble(b._view(), b._ticket)
    p = Pictures()
    p.feed(page)
    assert set(p.items) == set(SIZES) and len(set(p.items.values())) == 5
    assert "@@POSTER_" not in page
    assert "img-src data:" in page and "connect-src 'none'" in page


def test_each_localized_boot_document_stays_well_below_webview2_limit():
    # Keep >512 KiB margin even counting the UTF-16 backing string or the
    # temporary Base64 navigation URI (different host versions count differently).
    cap = 1536 * 1024
    b = Bridge({})
    for lang, _ in i18n.available_languages():
        b._cfg["language"] = lang
        html = assemble(b._view(), b._ticket)
        raw = html.encode("utf-8")
        assert max(len(raw), len(html.encode("utf-16le")),
                   len("data:text/html;charset=utf-8;base64,") + 4*((len(raw)+2)//3)) < cap, lang

