"""Contract checks for the local Studio presentation, not image snapshots."""
import base64
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from aipc.desktop_glass import Bridge, assemble

ART = Path(__file__).parents[1] / "aipc" / "art"


def test_release_categories_have_distinct_local_glyphs_and_no_network_resources():
    view = Bridge({})._view()
    js = (ART / "studio-ui.js").read_text()
    css = (ART / "studio-material.css").read_text()
    pairs = dict(re.findall(r"'([^']+)':'([^']+)'", re.search(r"const categoryGlyphs=\{([^}]+)\}", js)[1]))
    assert set(pairs) == {row[1] for row in view["tools"]}
    icons = dict(re.findall(r'\.tool-mark\[data-shape="([a-z]+)"\]\{--tool-svg:url\("data:image/svg\+xml;base64,([^"]+)', css))
    assert set(icons) == set(pairs.values()) and len(set(icons.values())) == 13
    for payload in icons.values():
        icon = ElementTree.fromstring(base64.b64decode(payload, validate=True))
        assert icon.get("viewBox") == "0 0 24 24"
        assert not any(e.tag.rsplit("}",1)[-1] in {"image","script","foreignObject","use"} for e in icon.iter())
    assert all(url.startswith(('data:image/svg+xml;base64,','#')) for url in re.findall(r'url\("([^"]+)"\)', css))
    assert '.catalog-rows::-webkit-scrollbar' in (ART / "kaplya.css").read_text()
    assert '@media(forced-colors:active)' in css and '@media(prefers-reduced-transparency:reduce)' in css


def test_each_view_has_a_noninteractive_illustration_and_no_duplicate_dom_ids():
    html = assemble(Bridge({})._view(), 'qa-source-only')
    class IDs(HTMLParser):
        def __init__(self):
            super().__init__();self.ids=Counter()
        def handle_starttag(self,tag,attrs):
            d=dict(attrs)
            if 'id' in d:self.ids[d['id']]+=1
            if 'optic-stack' in d.get('class','').split():
                assert tag=='img' and d['aria-hidden']=='true' and d['alt']==''
    p=IDs();p.feed(html)
    assert p.ids and all(n == 1 for n in p.ids.values())
    for item in ('catalog','diagnostics','activity','settings'):
        assert f'data-poster="{item}"' in html
    assert '@@MATERIAL@@' not in html and "connect-src 'none'" in html


def test_optical_canvas_fills_outer_frame_without_repainting_inner_controls():
    css = (ART / "studio-material.css").read_text()
    assert ".frame {position:relative;isolation:isolate;background:" in css
    assert ".frame:before {content:'';position:absolute;inset:0;" in css
    assert "html[data-atmosphere=dusk] .frame:before" in css
    assert ".shell:before" not in css
    assert "border-color:transparent;border-radius:0;box-shadow:none}" in css
    # Inner accessible controls keep their own visual focus; this is not a
    # blanket rule hiding all borders or outlines.
    assert "button:focus-visible" in (ART / "kaplya.css").read_text()
