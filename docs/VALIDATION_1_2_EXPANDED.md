# AiPC 1.2 expanded candidate — verification

Source baseline: the verified Fixed-Icons 1.2.0 source archive (SHA256 `7df0459e5ac61d19d180197095cb3f0af41ca31012485af5f49bb2ef3b421bc6`). Work is in a separate candidate directory; no existing install, IDE settings, or GitHub releases have been modified.

## Reproducible checks

```sh
python -m pip install -r requirements.txt
python -m compileall -q aipc tools
python tools/gen_tools_table.py --check
python -m pytest -q tests
node --test tests/desktop_ui_v12.node.cjs
```

The release workflow also executes the actual desktop JS tests. `tools/verify_desktop_package.py` checks the exact file set and streams every manifest hash before a desktop archive is accepted. A failed or interrupted ZIP build cannot replace the last verified ZIP. The checksum verifies file integrity, not trust in the publisher or Authenticode signing.

Run `python tools/verify_desktop_package.py <desktop-zip>` to recheck a downloaded archive without extracting or running executables.

Integrated preliminary run (before expanded language pack): **515 Python tests passed / 7 skipped**, and all 4 Node tests passed. The three optional Chromium tests were then run with an installed actual browser and all passed, leaving four platform-specific skipped tests. The browser test is not a native Windows executable test.

Windows native preliminary stage (20-locale build): desktop executable opened in 2.990 s. UI Automation verified the window, profile/catalog filter, search result and exact `semantic_find` signature, and Diagnostics returned the actual MCP SDK result. Warm Core initialize: 1.281–1.302 s full, 1.138 s compact; `tools/list` 6.56–6.66 ms full, 4.47 ms compact; representative clean call median 5.01–5.67 ms. These are comparable to the prior fast release, not evidence that every tool became faster. The native package had 2,296 manifest-verified files, all verified ZIP CRC, 130,631,104 bytes (SHA256 `23038a73fb95240dc038fdf11eb5e3b268d9253ca1f449bf8c53981273f6841f`). This archive predates the new localizations and is not the final expanded build. The Windows test suite had one test fixture discrepancy (Rich's legacy terminal clips one column); after explicitly selecting the same mode as the actual app, all 42 applicable TUI tests passed.

## Language coverage

English remains the default. 126 selectable locale variants, 125 distinct primary language codes, 198 UI keys per locale. The original 20 packs are retained unchanged. Among 106 new packs, 75 were generated locally by machine translation and 31 were authored separately by AI editors. New-entry accounting: 18,116 textually localized, 1,020 unchanged/technical literals, 1,852 intentionally labeled English fallback strings, totaling 20,988. All 106 content hashes were checked against the exact release overlay; 301 tests of localization and GUI passed, 1 skipped. Meaning sampling checked 1,184 pairs: 58 packs without a strong mismatch signal in the sample, 16 final effective packs still need human review, 32 are outside the classifier's covered languages. These are structured preview translations, not a guarantee of native fluency. See `LANGUAGE_COUNTS.json`, `LANGUAGE_QA.json` and `LANGUAGE_RELEASE_RECEIPT.json` for the detailed accounting.

The integrated 126-locale source passed a full cloud test suite before the last settings/maximize revision: 625 tests passed, four platform-specific skipped, 51 subtests passed. The five Node tests passed and the true Chromium tests were included. The final package re-runs verification after the last UI changes.

## Tool contract behavior

All 151 advertised MCP inputs, schema-valid illustrative examples, risk categories and all nine profiles were checked against SDK 1.30.0. Wrong types and unknown argument fields are rejected before execution. A genuine failure now sets MCP `isError=true` and includes its compact reason. This improves the model's ability to recover without treating a failed operation as a success. No new permission or bypass was added. This is contract validation, not a claim that every OS-specific action has been executed on a physical machine.

## Measured improvements

- Full-profile catalog detail lookup: five descriptions in one read-only request instead of six total requests (list and five lookups). In two paired, warm MCP 1.30 stdio runs, 35.976 → 6.583 ms and 25.771 → 4.540 ms. This is measured on local fixtures; not a 5× global speed or model inference claim.
- Optional semantic snapshot first page: one request instead of two. 437 vs 513 compact result bytes; 1.95 vs 2.64 ms on an instrumented synthetic fixture. A repeated 256-node diff went from 262 to 18 µs in the pure diff computation and from 996 to 763 µs in the guarded FastMCP fixture. Actual Windows/UIA latency was not measured by this cloud test.
- Snapshot cancellation and foreground checks remain mandatory. No background capture or automatic release of images was added. Partial snapshots never report unseen targets as definitely removed.

- Workspace/developer tools: schema-compatible improvements to 50 operations. In synthetic fixtures: Python nested-function analysis 27.36 → 2.63 ms, search in 12,000 lines 6.22 → 1.42 ms, JSON overview 3.87 → 1.47 ms, CSV profile 1.81 → 0.61 ms. Strict selected-workspace containment and input/output bounds retained.
- Studio: real catalog search, categories and profile filter; language search by code, native name and English name, including bidirectional layout; no tool invocation or implicit setting save from search.

- Catalog filter controls: custom AiPC glass dropdowns for Category and Tool profile, with independent highlighted and confirmed states, keyboard navigation/Enter/Escape, outside dismissal and RTL. Verified in both themes and narrow RTL layout with actual Chromium; 5 Node tests passed plus all 6 desktop browser/profile tests. The native preliminary build predates this small UI adjustment; the final build will verify it again.

The visual detail follow-up used consistent custom SVGs for selected-item checkmarks, dropdown chevrons, and the search-clear affordance. It retained the layout and passed the same six desktop browser/profile tests and five Node tests in the integrated checkout.

The last UI revision removes decorative settings counters and protocol badges, uses the same custom dropdowns for language/profile/theme, retains scrolling but hides scrollbar chrome, and supplies a user-operated maximize/restore button. The renderer is responsive at wide and narrow sizes; native WinForms maximize/restore must also be verified on Windows. The integrated final source passed 627 Python tests, 4 skipped, 51 subtests; 7 Node tests, and all four actual Chromium viewport cases (including 1920×1080, narrow RTL and 126 locales).

## Optical Studio design revision

The new local `art/studio-material.css` and native HTML renderer provide the unified optical material, compact catalog, new category pictograms, light/dark palettes, semantic focus and selected state, and flexible responsive layouts. The aesthetic was informed by Apple's material principles and open-source CSS/SVG refraction illustrations; no third-party JS, runtime network requests, desktop pixels or screen capture are used to produce the material. The actual content stays on readable surfaces. The SVG header ornament is noninteractive and hidden from assistive technology. Core permissions, message bridge, 151 contracts, 126 choices and tool operations are unchanged. Existing verified maximize and restore is preserved, and all content/keyboard test cases are re-run.

Windows baseline before the optical revision verified the actual 126 choices, Gujarati and nso search, saving Gujarati and changing back, hidden scrollbar functionality, and native maximize 1164×741 → 1920×1080 → exact original bounds. Real compiled baseline: first open 2.735s, repeated 1.437s, Core safe calls ~4.5–5.1ms, full/compact registry 151/20. Baseline ZIP: 132,095,196 bytes, SHA256 `35176efb2c9abf7eb70c492ed3c3a901825cd8491aebafabb1b454dfb5e9239d`. This is a separate verified predecessor, not the current theme's native verification.

The final optical source test suite passed **629 Python tests**, four platform-dependent skips, 51 subtests and all seven Node tests; real Chromium rendered the five pages in 1180×780 and 1920×1080 light/dark, and narrow 620×490 Persian RTL. No horizontal overflow or JavaScript errors were observed in the exercised flows. The source matches the 126-choice overlay, with no change to translation hashes. Native final-theme package verification is separate.

The project remains a local MCP server. Model response time, screen access and platform integration differ across providers and operating systems; a local metadata benchmark is not a measurement of model reasoning speed or continuous inference FPS.
