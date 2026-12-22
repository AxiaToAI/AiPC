# Desktop and console languages

English is the default in the desktop app and console, regardless of the operating system locale. The desktop Settings page and the console use the same language preference. In the interactive console, press **L**, type part of a native name or its code, then press **Enter**. You can also use **Settings → Language**. **Esc** leaves your preference unchanged. In a non-interactive terminal the picker accepts a listed number or language code.

| Code | Menu language | Code | Menu language |
|---|---|---|---|
| en | English | ru | Русский |
| de | Deutsch | fr | Français |
| es | Español | pt-BR | Português (Brasil) |
| it | Italiano | nl | Nederlands |
| pl | Polski | uk | Українська |
| tr | Türkçe | ar | العربية |
| hi | हिन्दी | id | Bahasa Indonesia |
| vi | Tiếng Việt | th | ไทย |
| zh-CN | 简体中文 | zh-TW | 繁體中文 |
| ja | 日本語 | ko | 한국어 |

## Coverage

Final Performance adds 480 translations across 18 locales. 38/126 variants have no marked [EN] fallback across 198 core and 52 adapter keys; 4,876 marked fallbacks remain (1,558 core, 3,318 adapter). Counts verified against loaded catalogs, not native-reviewed.

All 126 included packs cover the same 198 string keys: desktop overview, tool profiles, permissions, activity, diagnostics, menu actions and hints, settings, dashboard search, tool catalog controls, self-test and status labels, diagnostics, update prompts and lifecycle messages. Product names, protocol/tool IDs, physical keys, IDE names, CLI parameters, raw operating-system errors and third-party diagnostics are not translated. A language pack is an interface preference, not a promise about a connected model’s linguistic ability.

The registry is closed: regional aliases such as `fr_CA.UTF-8`, `pt_BR`, `zh-Hant-HK` and `zh-Hans` resolve to supported packs. Set `language: zh-TW` in the AiPC configuration file for a specific choice. Legacy `lang` is respected when the new English default has not been changed. Unsupported codes resolve to English. For unknown message keys, a supplied fallback or the key itself is returned.

Use a UTF-8 terminal with a font covering the chosen script. Wide CJK letters and combining marks occupy a different number of display cells than Unicode code points. Arabic text is stored in logical reading order; correct bidirectional display and glyph shaping depend on the terminal and font. The dashboard grid and physical keyboard shortcuts do not mirror in RTL. Locales have automated key, plural, formatting, alias and console-render checks, not a claim of native-speaker review across every language.

## Contributing

EN and RU are in `aipc/i18n.py`; additional packs live in `aipc/locales/`. Keep message keys stable and preserve all named format arguments (for example `{err}`, `{n}`, `{pid}`). Add new strings to **every** pack. Add a new language to the native-name registry and to the static loader (the explicit imports keep standalone executable builds discoverable). Run:

```sh
python -m pytest -q tests/test_i18n.py tests/test_i18n_v12.py tests/test_tui_v12.py
```

## Additional offline language packs

106 additional locally translated or AI-authored packs; 126 selectable locales / 125 primary language codes including the original catalogs. These are structurally tested machine translations, not native-speaker-certified translations. Technical parameters, product names and format fields are protected. For unreviewed high-impact prompts, status labels and controls, an explicitly marked [EN] original replaces the unverifiable machine translation. These English safety keys are counted separately for each pack; a key existing is not proof every individual label has been translated. See LANGUAGE_QA.json for the machine translator, source-copy count and independent language-ID signals for each pack. No model, network connection or API key is needed to switch languages.

- `af` Afrikaans (Afrikaans)
- `am` አማርኛ (Amharic)
- `as` অসমীয়া (Assamese)
- `ast` asturianu (Asturian)
- `az` azərbaycan (Azerbaijani)
- `ba` башҡорт (Bashkir)
- `be` беларуская (Belarusian)
- `bg` български (Bulgarian)
- `bho` भोजपुरी (Bhojpuri)
- `bn` বাংলা (Bangla)
- `bo` བོད་སྐད་ (Tibetan)
- `br` brezhoneg (Breton)
- `bs` bosanski (Bosnian)
- `ca` català (Catalan)
- `ceb` Cebuano (Cebuano)
- `co` corsu (Corsican)
- `cs` čeština (Czech)
- `cy` Cymraeg (Welsh)
- `da` dansk (Danish)
- `dv` ދިވެހިބަސް (Divehi)
- `dz` རྫོང་ཁ (Dzongkha)
- `el` Ελληνικά (Greek)
- `eo` Esperanto (Esperanto)
- `et` eesti (Estonian)
- `eu` euskara (Basque)
- `fa` فارسی (Persian)
- `fi` suomi (Finnish)
- `fil` Filipino (Filipino)
- `fo` føroyskt (Faroese)
- `fy` Frysk (Western Frisian)
- `ga` Gaeilge (Irish)
- `gd` Gàidhlig (Scottish Gaelic)
- `gl` galego (Galician)
- `gn` avañe’ẽ (Guarani)
- `gu` ગુજરાતી (Gujarati)
- `ha` Hausa (Hausa)
- `haw` ʻŌlelo Hawaiʻi (Hawaiian)
- `he` עברית (Hebrew)
- `hr` hrvatski (Croatian)
- `ht` Kreyòl Ayisyen (Haitian Creole)
- `hu` magyar (Hungarian)
- `hy` հայերեն (Armenian)
- `ig` Asụsụ Igbo (Igbo)
- `is` íslenska (Icelandic)
- `jv` Jawa (Javanese)
- `ka` ქართული (Georgian)
- `kk` қазақ тілі (Kazakh)
- `km` ខ្មែរ (Khmer)
- `kn` ಕನ್ನಡ (Kannada)
- `ku` kurdî (kurmancî) (Kurdish)
- `ky` кыргызча (Kyrgyz)
- `la` Latina (Latin)
- `lb` Lëtzebuergesch (Luxembourgish)
- `lg` Luganda (Ganda)
- `lo` ລາວ (Lao)
- `lt` lietuvių (Lithuanian)
- `lv` latviešu (Latvian)
- `mg` Malagasy (Malagasy)
- `mi` Māori (Māori)
- `mk` македонски (Macedonian)
- `ml` മലയാളം (Malayalam)
- `mn` монгол (Mongolian)
- `mr` मराठी (Marathi)
- `ms` Melayu (Malay)
- `mt` Malti (Maltese)
- `my` မြန်မာ (Burmese)
- `ne` नेपाली (Nepali)
- `no` norsk (Norwegian)
- `nso` Sesotho sa Leboa (Northern Sotho)
- `ny` Nyanja (Nyanja)
- `oc` occitan (Occitan)
- `om` Oromoo (Oromo)
- `or` ଓଡ଼ିଆ (Odia)
- `pa` ਪੰਜਾਬੀ (Punjabi)
- `ps` پښتو (Pashto)
- `qu` Runasimi (Quechua)
- `rm` rumantsch (Romansh)
- `ro` română (Romanian)
- `rw` Ikinyarwanda (Kinyarwanda)
- `sa` संस्कृत भाषा (Sanskrit)
- `sd` سنڌي (Sindhi)
- `se` davvisámegiella (Northern Sami)
- `si` සිංහල (Sinhala)
- `sk` slovenčina (Slovak)
- `sl` slovenščina (Slovenian)
- `sn` chiShona (Shona)
- `so` Soomaali (Somali)
- `sq` shqip (Albanian)
- `sr` српски (Serbian)
- `st` Sesotho (Southern Sotho)
- `su` Basa Sunda (Sundanese)
- `sv` svenska (Swedish)
- `sw` Kiswahili (Swahili)
- `ta` தமிழ் (Tamil)
- `te` తెలుగు (Telugu)
- `tg` тоҷикӣ (Tajik)
- `ti` ትግርኛ (Tigrinya)
- `tk` türkmen dili (Turkmen)
- `tt` татар (Tatar)
- `ug` ئۇيغۇرچە (Uyghur)
- `ur` اردو (Urdu)
- `uz` o‘zbek (Uzbek)
- `xh` IsiXhosa (Xhosa)
- `yi` ייִדיש (Yiddish)
- `yo` Èdè Yorùbá (Yoruba)
- `zu` isiZulu (Zulu)

The frozen application uses available system Unicode fonts. Offline translations and RTL direction have been regression-tested in the application view; these checks do not certify every glyph on every Windows installation. If a rare script appears as boxes, an appropriate system font is needed.
