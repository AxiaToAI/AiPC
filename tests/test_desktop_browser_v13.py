"""Opt-in real Chromium tests for the shipped local GUI renderer.

Set AIPC_CHROMIUM_BIN to an installed headless Chromium binary; neither the
test nor AiPC downloads a browser. Native Windows exe tests are separate.
"""
import os

import pytest

from aipc.desktop_glass import Bridge, assemble


@pytest.mark.skipif(not os.environ.get("AIPC_CHROMIUM_BIN"), reason="no optional test browser")
@pytest.mark.parametrize("theme,lang,width,height", [
    ("light","en",1180,780), ("dark","en",1180,780), ("light","en",1920,1080), ("light","ar",620,490)
])
def test_local_renderer_search_filter_language_and_rtl(tmp_path, theme, lang, width, height):
    playwright = pytest.importorskip("playwright.sync_api")
    view = Bridge({"language":lang,"ui":{"desktop_theme":theme}})._view()
    html = assemble(view, "preview-only")
    path = tmp_path / "studio.html"
    path.write_text(html, encoding="utf-8")
    with playwright.sync_playwright() as platform:
        browser = platform.chromium.launch(
            executable_path=os.environ["AIPC_CHROMIUM_BIN"],
            args=["--disable-dev-shm-usage","--disable-gpu"],
            headless=True,
        )
        page = browser.new_page(viewport={"width":width,"height":height})
        errors=[]
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(path.as_uri())
        assert page.locator("#connect").is_disabled()  # no privileged browser channel
        page.locator("#homeQuery").fill("workspace")
        page.locator("#homeQuery").press("Enter")
        assert page.locator("#toolSearch").input_value() == "workspace"
        assert page.locator("#catalogRows .tool-result").count() > 0
        category = page.locator("#catalogCategory")
        profile = page.locator("#catalogProfile")
        assert category.get_attribute("role") == "combobox"
        assert not page.locator(".catalog-controls select").count()
        results=page.locator("#catalogRows")
        results.hover()
        page.mouse.wheel(0,175)
        assert results.evaluate("""async e=>{for(let i=0;i<60;i++){if(e.scrollTop>0)return true;
            await new Promise(r=>requestAnimationFrame(r))}return false}""")
        category.press("Enter")
        assert category.get_attribute("aria-expanded") == "true"
        assert page.locator("#catalogRows").evaluate("e=>getComputedStyle(e).scrollbarWidth") == "none"
        assert page.locator("#catalogCategoryList").evaluate("e=>getComputedStyle(e).scrollbarWidth") == "none"
        # Scroll remains functional with hidden chrome.
        page.locator("#catalogCategoryList").hover()
        page.mouse.wheel(0,200)
        assert page.locator("#catalogCategoryList").evaluate(
            """async e=>{for(let i=0;i<60;i++){if(e.scrollTop>0)return true;
               await new Promise(r=>requestAnimationFrame(r))}return false}"""
        )
        category.press("End")
        assert page.locator("#catalogCategoryList [aria-selected=true]").get_attribute("data-value") == ""
        category.press("Escape")
        assert page.locator("#catalogCategory:focus").count() == 1
        assert category.get_attribute("aria-expanded") == "false"
        assert page.locator("#sheet").is_visible()
        category.press("ArrowDown")
        category.press("w")
        category.press("Enter")
        selected = page.locator("#catalogCategoryList [aria-selected=true]")
        assert selected.get_attribute("data-value") == "Workspace"
        assert page.locator("#catalogRows .tool-result").count() > 0
        category.click()
        page.locator("#toolSearch").click()
        assert category.get_attribute("aria-expanded") == "false"
        category.click()
        profile.click()
        assert category.get_attribute("aria-expanded") == "false"
        assert profile.get_attribute("aria-expanded") == "true"
        # Results and running configuration don't change until commit.
        page.locator("#catalogProfileList [data-value=minimal]").click()
        assert page.locator("#catalogRows .tool-result").count() == 0
        page.locator("[data-page=settings]").click()
        assert not page.locator(".settings-form select,#languageCount").count()
        assert "MCP / stdio" not in page.locator("#sheetBody").inner_text()
        assert page.locator("#maximizeButton").is_visible()
        assert page.locator("#maximizeButton").is_disabled()  # native guard absent
        needle=page.locator("#languageSearch")
        needle.click()
        assert page.locator("#languageOptions [role=option]").count() == len(view["languages"])
        assert page.locator("#languageOptions").evaluate("e => getComputedStyle(e).scrollbarWidth") == "none"
        needle.fill("German")
        assert page.locator("#languageOptions [role=option][data-value=de]").is_visible()
        needle.press("Enter")
        assert needle.input_value().endswith("de")
        needle.click();needle.fill("zzz-unmatched");needle.press("Escape")
        assert needle.input_value().endswith("de")
        page.locator("#settingsTheme").click();page.locator("#settingsThemeList [data-value=dark]").click()
        assert page.locator("#settingsSave").is_visible()
        assert page.locator("html").get_attribute("data-atmosphere") == ("dusk" if theme=="dark" else "dawn")
        if width==1920:
            assert page.locator(".inner").bounding_box()["width"] > 1200
        assert page.locator("html").get_attribute("dir") == ("rtl" if lang=="ar" else "ltr")
        assert page.evaluate("document.querySelector('.work').scrollWidth <= document.querySelector('.work').clientWidth")
        assert not errors
        browser.close()
