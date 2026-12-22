# AiPC Studio: local operator workspace

The desktop UI opens offline. Browsing the tool index, looking at a signature, selecting a catalog filter or searching for a language does not call an MCP tool or start a session.

- Type into the overview search and press **Enter**, use **Ctrl+K**, or choose a category below the catalog count.
- Search matches tool IDs, arguments, descriptions, categories and access classifications. Spaces match separated parts of a technical ID. Exact IDs rank first.
- Catalog filters apply only to the list. Select a row to inspect the full signature and profiles; use the up/down arrows to move between results.
- Clicking the profile next to **Tool profile** opens the index scoped to that profile. Counts describe the release catalog; a live session separately reports what it actually exposed.
- In Settings, search languages by native name, English name (when supported by the installed browser) or locale code, select an option, then save. Typing alone never changes language. Changes to the tool profile apply to the next connection. Technical IDs remain unchanged across locales.
- To regenerate the offline profile index after rebuilding the release contracts, run `python tools/gen_studio_profile_map.py`; use `--check` in CI. If the catalog and profile index disagree, the GUI falls back to the full inventory rather than displaying a guessed profile count.
- The portable Windows app uses its tested WebView2 bridge. Optional browser renderer QA: set `AIPC_CHROMIUM_BIN` to an installed Chromium binary and run `pytest -q tests/test_desktop_browser_v13.py`. This is not a substitute for checking the packaged Windows executable.
