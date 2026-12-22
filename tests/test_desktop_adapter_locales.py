from string import Formatter

import pytest

from aipc import desktop_adapters, i18n
from aipc.desktop_adapter_strings import ADAPTER_KEYS, FULL_PANEL_LOCALES, labels

CORE = set("en ru de fr es pt-BR it nl pl uk tr ar hi id vi th zh-CN zh-TW ja ko".split())


def test_english_default_and_fallback():
    baseline = labels()
    assert baseline == labels("en") == labels("zz-ZZ")
    assert baseline["models"] == "Models"
    assert all(not text.startswith("[EN] ") for text in baseline.values())
    assert len(ADAPTER_KEYS) == len(set(ADAPTER_KEYS)) == 52


def test_core_locale_coverage():
    assert CORE <= FULL_PANEL_LOCALES
    for code in FULL_PANEL_LOCALES:
        catalog = labels(code)
        assert not any(v.startswith("[EN] ") for v in catalog.values())
        assert "AiPC" in catalog["limits"]
        assert catalog["yes"] != catalog["no"]
        assert catalog["documented"] != catalog["discovered"]


@pytest.mark.parametrize("code", [code for code, _ in i18n.available_languages()])
def test_actual_desktop_bootstrap_for_every_selectable_locale(code):
    baseline, panel = labels(), desktop_adapters.bootstrap({}, code)["labels"]
    assert tuple(panel) == ADAPTER_KEYS
    format_fields = lambda text: [x[1:] for x in Formatter().parse(text) if x[1] is not None]
    for key, value in panel.items():
        assert value.strip() and "\ufffd" not in value and "\x00" not in value
        assert format_fields(value) == format_fields(baseline[key])
        if value.startswith("[EN] "):
            assert value[5:] == baseline[key]


def test_region_alias_and_rtl_preserved():
    assert i18n.is_rtl("ar-EG") and i18n.is_rtl("fa")
    assert not i18n.is_rtl("zh-Hant")
    assert labels("zh-Hant") == labels("zh-TW") != labels("zh-CN")
    assert labels("ar-EG") == labels("ar") != labels()
    assert any("\u0600" <= ch <= "\u06ff" for ch in labels("ar")["continuous"])


def test_returned_dictionaries_are_isolated():
    panel = labels("ru")
    panel["models"] = "unused"
    assert labels("ru")["models"] != "unused"

