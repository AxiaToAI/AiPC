"""Contract for the offline native icon set; no renderer or downloads required."""

import base64
import re
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

ART = Path(__file__).parents[1] / "aipc" / "art"


def test_icons_are_embedded_consistent_vectors_and_all_controls_have_a_glyph():
    css = (ART / "kaplya.css").read_text(encoding="utf-8")
    page = (ART / "studio-shell.html").read_text(encoding="utf-8")
    js = (ART / "studio-ui.js").read_text(encoding="utf-8")
    matches = re.findall(
        r'(?m)^([^{}\n]{1,60})\{--art:url\("data:image/svg\+xml;base64,([^"]+)"\)\}', css
    )
    assert len(matches) == 16  # 13 normal marks plus stop / pinned / restore
    selectors = {selector.strip() for selector, _ in matches}
    for _, payload in matches:
        svg = ElementTree.fromstring(base64.b64decode(payload, validate=True))
        assert svg.get("viewBox") == "0 0 24 24"
        assert svg.get("stroke-width") == "1.85"
        assert all(
            element.tag.split("}")[-1] in {"svg", "g", "path", "circle", "rect"}
            and all(k.split("}")[-1] not in {"href", "style"} for k in element.attrib)
            for element in svg.iter()
        )
    for icon in set(re.findall(r"ic ic-([a-z-]+)", page + js)):
        assert ".ic-" + icon in selectors
    assert "html[data-live=true] .ic-play" in selectors
    assert ".wbtn[aria-pressed=true] .ic-pin" in selectors


def test_each_inline_icon_is_hidden_from_screenreaders_and_rail_is_named():
    class Reader(HTMLParser):
        def handle_starttag(self, tag, attrs):
            data = dict(attrs)
            if "ic" in data.get("class", "").split():
                assert data.get("aria-hidden") == "true"
            if "data-page" in data or data.get("class") == "wbtn":
                assert data.get("aria-label")

    Reader().feed((ART / "studio-shell.html").read_text(encoding="utf-8"))
