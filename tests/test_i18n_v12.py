"""Release gates for the console catalog: check the pack, not the fallback."""
from collections import Counter
import os
from string import Formatter

import pytest

from aipc import i18n


def _fields(msg):
    return Counter((field, spec, conv) for _, field, spec, conv in Formatter().parse(msg) if field is not None)


SUPPORTED = "en ru de fr es pt-BR it nl pl uk tr ar hi id vi th zh-CN zh-TW ja ko".split()


def test_picker_offers_all_native_names_once():
    choices = i18n.available_languages()
    assert [code for code, _ in choices][:len(SUPPORTED)] == SUPPORTED
    assert len({name for _, name in choices}) == len(choices)
    assert all(i18n.locale_name(code) == label for code, label in choices)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_complete_native_catalog_without_fallback_and_format(locale):
    pack = i18n.catalog(locale)
    assert set(pack) == set(i18n.EN)
    for key, base in i18n.EN.items():
        localized = pack[key]
        assert isinstance(localized, str) and localized.strip(), (locale, key)
        assert _fields(base) == _fields(localized), (locale, key, localized)
        assert i18n.t(key, lang=locale) == localized
        assert localized == localized.encode("utf-8", "strict").decode("utf-8")
    if locale != "en":
        # Native brands, physical key names and borrowed terms can coincide.
        assert sum(pack[key] != value for key, value in i18n.EN.items()) > len(pack) * .8


@pytest.mark.parametrize("raw,expected", [
    ("de_DE.UTF-8", "de"), ("pt_BR", "pt-BR"), ("pt", "pt-BR"),
    ("zh-Hant-HK", "zh-TW"), ("zh-hans", "zh-CN"), ("zh-HK", "zh-TW"),
    ("ZH_hant_CN", "zh-TW"), ("fr_CA", "fr"), ("in_ID", "id"),
    (None, "en"), ("../bad/path", "en"), ("", "en"), ("xx", "en"),
])
def test_locale_alias_and_closed_fallback(raw, expected):
    assert i18n.normalize_language(raw) == expected
    assert i18n.catalog(raw) is i18n.catalog(expected)


def test_current_ignores_os_locale_when_unconfigured(monkeypatch, tmp_path):
    monkeypatch.setenv("AIPC_HOME", os.fspath(tmp_path))
    monkeypatch.setenv("LANG", "ar_SA.UTF-8")
    assert i18n.current_lang() == "en"


def test_current_legacy_and_canonical(monkeypatch):
    from aipc import config
    monkeypatch.setattr(config, "load_config", lambda: {"language": "en", "lang": "ru"})
    assert i18n.current_lang() == "ru"
    monkeypatch.setattr(config, "load_config", lambda: {"language": "uk_UA", "lang": "ru"})
    assert i18n.current_lang() == "uk"


@pytest.mark.parametrize("code,count,want", [
    ("ru", 21, "21 инструмент"), ("uk", 24, "24 інструменти"),
    ("pl", 21, "21 narzędzi"), ("pl", 3, "3 narzędzia"), ("en", 0, "0 tools"),
    ("fr", 0, "0 outil"), ("tr", 4, "4 araç"),
    ("zh-TW", 6, "6 個工具"), ("ja", 3, "ツール 3 個"), ("ar", 2, "عدد الأدوات: 2"),
])
def test_local_count_phrase(code, count, want):
    assert i18n.tools_word(count, code) == want


def test_width_and_clipping():
    assert i18n.cell_width("e\u0301日本") == 5
    assert i18n.clip_cells("e\u0301日本", 3) == "e\u0301日"
    assert i18n.clip_cells("A界B", 2) == "A"
    assert i18n.clip_cells("A👩‍💻B", 3) == "A👩‍💻"
    assert i18n.is_rtl("ar-SA") and not i18n.is_rtl("ja")


def test_wizard_cancel_does_not_save(monkeypatch):
    from aipc import menu, setup_wizard
    monkeypatch.setattr(menu, "pick_language", lambda: None)
    monkeypatch.setattr(setup_wizard, "save_config", lambda _: pytest.fail("saved on cancel"))
    setup_wizard.choose_lang()


def test_wizard_saves_canonical_and_displays_native_name(monkeypatch):
    from aipc import menu, setup_wizard
    saved, cards = [], []
    monkeypatch.setattr(menu, "pick_language", lambda: "zh-TW")
    monkeypatch.setattr(menu, "show_card", lambda title, body, **kw: cards.append((title, body)))
    monkeypatch.setattr(menu, "pause", lambda: None)
    monkeypatch.setattr(setup_wizard, "load_config", lambda: {"lang": "ru", "mode": "ask"})
    monkeypatch.setattr(setup_wizard, "save_config", saved.append)
    setup_wizard.choose_lang()
    assert saved == [{"language": "zh-TW", "mode": "ask"}]
    assert len(cards) == 1 and "繁體中文" in cards[0][1]


@pytest.mark.parametrize("locale", SUPPORTED)
def test_console_frame_has_language_specific_labels(locale):
    # Exercise the renderer users see in the release, not a catalog export.
    from io import StringIO
    from rich.cells import cell_len
    from rich.console import Console
    from aipc.menu import MenuItem, MenuState
    from aipc.tui_v12 import Desk, render

    run = i18n.t("menu.run", lang=locale)
    state = MenuState(title="", items=[MenuItem(run, "run")], groups=None,
                      selected=0, mode="ask", lang=locale, theme="green",
                      core_running=False, version="1.2.0", no_color=True, ascii=False,
                      tools=150, show_title=False)
    buffer = StringIO()
    Console(file=buffer, width=92, color_system=None).print(render(state, Desk(), 92, 24))
    frame = buffer.getvalue()
    assert run in frame and i18n.t("core.stopped", lang=locale) in frame
    assert max(map(cell_len, frame.splitlines())) <= 92


def test_desktop_contract_preserves_console_catalog():
    suffixes = """
        overview activity profile catalog_desc overview_desc settings_desc diag_desc activity_desc
        no_events save saved refresh check ready idle category access all recent consent inspect
        environment connection profile_hint mode_hint settings_note ok issue started finished
        stop_confirm no_result
        workspace available localonly connection_hint session connected disconnected close dark light minimize pin time value connect_confirm
    """.split()
    required = {"desktop." + name for name in suffixes}
    # These are reviewed, self-contained on-device translations, not names of
    # fallback UI entries. Protocol IDs and tool signatures stay untouched.
    assert len(i18n.EN.keys() - {k for k in i18n.EN if k.startswith("desktop.")}) >= 151
    for code, _ in i18n.available_languages():
        pack = i18n.catalog(code)
        assert required <= pack.keys()
        if code != "en":
            for key in ("desktop.overview_desc", "desktop.activity_desc", "desktop.stop_confirm"):
                assert pack[key] != i18n.EN[key]


def test_packaged_desktop_frontend_labels_exist_in_every_pack():
    """Don't let a JS key leak into visible UI or an accessible button label."""
    from pathlib import Path
    import re
    frontend = Path(i18n.__file__).parent / "art" / "studio-ui.js"
    keys = set(re.findall(
        r"""['"]((?:desktop|tui|title|act|menu|core|footer|hdr|setup)\.[a-z._]+)['"]""",
        frontend.read_text(encoding="utf-8"),
    ))
    assert {"desktop.close", "desktop.workspace", "desktop.disconnected"} <= keys
    for code, _ in i18n.available_languages():
        assert keys <= i18n.catalog(code).keys(), (code, keys - i18n.catalog(code).keys())
