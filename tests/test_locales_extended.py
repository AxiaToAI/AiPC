"""Validate all installed packs through the desktop view and its public preference API."""
import re
from string import Formatter
import pytest
from aipc import i18n
from aipc.locales.extended_index import EXTRA

@pytest.mark.parametrize("code", list(EXTRA))
def test_offline_desktop_locale(code):
    from aipc.desktop_v12 import apply_preferences, preferences
    cfg=apply_preferences({}, code, "compact", "dark")
    assert preferences(cfg)[0] == code
    native, english, rtl=EXTRA[code]
    assert i18n.locale_name(code) == native and i18n.english_name(code) == english
    assert i18n.is_rtl(code) == rtl
    assert i18n.normalize_language(code.upper()+"_XX.UTF-8") == code
    from aipc.desktop_glass import Bridge, assemble
    view=Bridge(cfg)._view()
    assert view["lang"] == code
    assert code in dict(view["languages"])
    assert view["strings"] == dict(i18n.catalog(code))
    frame=assemble(view, "test-locale-render-ticket")
    assert "@@DATA@@" not in frame and code in frame
    pack=i18n.catalog(code)
    assert pack.keys()==i18n.EN.keys()
    def fields(s):
        return sorted((k,c or "",v) for _,k,v,c in Formatter().parse(s) if k is not None)
    for k,v in pack.items():
        assert v.strip() and fields(v)==fields(i18n.EN[k]), (code,k)
        assert i18n.t(k,lang=code)==v
    for k,value in {"mode.ask":"ask","mode.auto":"auto","mode.ro":"read-only","st.term":"run_cmd","setup.browser.body":"--remote-debugging-port=9222"}.items():
        assert value in pack[k],(code,k)
    assert pack["desktop.connected"] != pack["desktop.disconnected"]
    assert pack["desktop.dark"] != pack["desktop.light"]
    assert len({i18n.t(k,lang=code) for k in ("desktop.workspace","desktop.activity","tools.one","menu.stop")}) >= 3

def test_registered_languages_have_unique_codes_and_catalogs():
    locales=i18n.available_languages()
    assert len(locales)==len({k for k,_ in locales})
    assert len({tuple(sorted(i18n.catalog(k).items())) for k,_ in locales}) == len(locales)
