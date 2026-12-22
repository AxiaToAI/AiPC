# AiPC 1.2.0 — Final Performance

## Measurements against 1.1.1

Same Windows 11 hardware, Python 3.13.15, MCP SDK 1.30.0; fresh processes with warm OS caches, isolated homes and synthetic data. File calls use actual MCP stdio/SDK, 300 synthetic files, 48 samples per operation. Durations in milliseconds. Speedup = old/new.

| Operation | 1.1.1 median | 1.2 median | Speedup | p95 old → new |
|---|---:|---:|---:|---:|
| fs_read | 25.92 | 4.70 | 5.52× | 27.39 → 5.01 |
| fs_list | 31.64 | 4.63 | 6.83× | 33.38 → 5.10 |
| fs_stat | 25.70 | 4.23 | 6.08× | 27.56 → 4.64 |
| fs_find | 26.23 | 4.34 | 6.05× | 28.00 → 4.65 |

MCP fresh startup (6 runs/profile): minimal 995.47→820.59 ms (17.6% lower), browser 1015.29→819.94 (19.2% lower), full 1029.38→938.44 (8.8% lower, non-equivalent tool count 70→151). Warm list: minimal 2.27→2.27, browser 2.51→2.56, full 3.92→5.90, larger payload. Median status full 6.68→2.94, min 6.52→2.89, browser 6.58→2.98. Full status p95 7.21→3.23, but latest minimal/browser p95 outliers 19.56/27.35 vs old 6.98/7.25. Earlier paired runs show low p95; tail behavior is not guaranteed. No claim that all paths are faster.

## Change against Adaptive-Next pre-final candidate

Local synthetic fixtures, p95 per call; milliseconds. GUI import excludes process/WebView startup. JPEG adapter measures already reviewed data only, not capture or model processing.

| Local operation | Adaptive median | Final median | p95 old → new |
|---|---:|---:|---:|
| desktop_module_import | 91.1878 | 40.0794 | 93.6099 → 41.3152 |
| config_hot | 0.2250 | 0.0700 | 0.2492 → 0.0738 |
| audit_tail_80_of_240 | 2.8981 | 0.9999 | 3.1133 → 1.0234 |
| guarded_python_syntax | 1.4599 | 0.7239 | 1.5779 → 0.7976 |
| models_empty_page | 0.1230 | 0.0093 | 0.1285 → 0.0104 |
| models_one_term | 0.5663 | 0.1221 | 0.5898 → 0.1892 |
| models_two_terms | 0.5849 | 0.1442 | 0.6064 → 0.1508 |
| clients_one_term | 0.0323 | 0.0144 | 0.0493 → 0.0155 |
| desktop_filter_two_terms | 0.1090 | 0.1069 | 0.1141 → 0.1202 |
| indent_80000chars | 18.6123 | 10.5562 | 19.1433 → 11.0642 |
| assemble_html_en | 6.3302 | 3.3535 | 6.6921 → 3.5209 |
| reviewed_image_3 | 2.3368 | 0.0074 | 2.4731 → 0.0076 |

Minimal/browser direct paired pre-lazy experiment: minimal 827.95→802.53 ms; browser 826.21→804.98 ms. Final full startup 898.11→938.44 vs Adaptive; no general startup speed claim. Main cold cost is SDK startup. Optimizations preserve exposed schemas, live policy checks, consent, redaction and bounded results. Polling responds sooner during connection changes (125ms vs 1200ms), not model inference.

## Tool metadata and languages

Full 151: 49,376 B / 10,598 o200k tokens / 10,306 cl100k; compact20 7,562 B / 1,701 / 1,649; minimal12 3,864 B / 867 / 840. Revision-aware full metadata: 266 B / 94 / 93, >99% byte reduction for clients that use the resource; normal full listings still include all schemas. Metadata tokenizer estimate, not model billing or end-to-end inference latency.

1719 model IDs (55 documented, 1664 conservative discovery), 63 client/harness records (23 documented-format previews, 9 documented MCP support, 31 discovery-only). No claim every model/client is compatible. English default; 126 exposed UI variants, 125 primary language codes; 38 complete variants across 198 core + 52 adapter keys, 4,876 marked [EN] fallbacks in the rest. 480 new translations, no native certification. No unapproved metadata fetching.

## Verification

1058 pytest passed, 14 skipped, 47 subtests passed; 10/10 Node tests. All 151 input schemas exactly match reference; invalid argument contract matrix; 8 frozen Windows Core profiles passed (native SDK handshake, schemas/revision, prompt scopes, status and invalid refusal). Windows package verified 2,306 files. This is not exhaustive real-world execution of 151 tools, nor macOS/Linux verification; full model reasoning at 60 FPS is not demonstrated. Native window checks are recorded separately. Raw evidence in `performance-1.2/`.

Native desktop: window visible in 2.190 s and 1.257 s on two isolated launches (not a comparative benchmark). Model/client save, unknown fallback, metadata default OFF, native Diagnostics, 1920×1080 maximize/restore, DWM rounded restore, catalog search, all 126 language options and language search/scroll passed. First language navigation test errored in its harness; corrected standalone test passed picker/search/scroll, not persistence. Catalog scroll movement not demonstrated.
