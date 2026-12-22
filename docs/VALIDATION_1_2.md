# AiPC 1.2 validation notes (candidate)

Linux development suite: 469 passed, 4 skipped, 51 subtests; 47 of the passing tests execute the new pure tools' documented examples. Real stdio initialization lists 151 distinct tools. All 151 declared argument examples passed JSON Schema validation. A successful schema test does not imply a tool works on every platform or that every model knows how to use it.

Measured JSON list (name, description, input schema; compact UTF-8 bytes, not tokenizer-specific token counts):

| Profile | Tools | Bytes |
|---|---:|---:|
| minimal | 12 | 3,489 |
| browser | 20 | 5,605 |
| compact | 20 | 6,779 |
| vision | 26 | 8,855 |
| workspace | 55 | 17,154 |
| developer | 27 | 7,179 |
| semantic | 24 | 8,195 |
| diagnostics | 20 | 5,475 |
| full | 151 | 44,709 |

Compact reduces the discovery payload by 84.8% relative to full. Use full only for clients that need the complete catalog. No universal token count or model compatibility is guaranteed.

- Synthetic visual observation: 118 acquired samples in 2 seconds at 1920×1080, two reviewed frames selected. Live Windows capture rate and remote model inference rate have not been asserted.
- Semantic fixture (64 nodes): full text 10,987 bytes → compact 4,942 bytes; unchanged diff 118 bytes.
- GUI verification, real Windows hardware/tool integration and packaging require separate native smoke checks.
- The package is unsigned unless separately signed with a verified certificate. Only use in your own authorized environment; approval rules and read-only mode are not a full OS sandbox.

## Performance optimization, final candidate

Same cloud fixture, median of five repeated batches; actual local wall time, not LLM speed.

| Local operation | Previous | Optimized |
|---|---:|---:|
| Configuration read / policy settings | 3.349 ms | 0.046–0.076 ms |
| Guarded safe tool (policy, audit, syntax) | 10.736 ms | 0.270–0.397 ms |
| Path gate | 0.567 ms | 0.134–0.150 ms |
| Directory list, 2,000 files | 8.376 ms | 0.787 ms |
| Find first 50 synthetic files | 0.966 ms | 0.212 ms |
| Text UI: guarded MCP 100 rows, synthetic 256-control tree | 3.32 ms | 0.53 ms |
| Vision synthetic 1080p 120 buffers, 3 reviewed outputs | 360 ms | 186 ms |
| Linux full MCP cold initialize | 772.3 ms | 513.7 ms |

Reproduce local measurements with `python tools/bench_core_v12.py`, semantic fixture with `python tools/bench_semantic_v12.py`, vision with `python -m tools.bench_vision --repeats 8 --paced`. Warm cache only holds parsed config; file fingerprint is checked on each call and malformed/unavailable settings fail closed. Emergency stop, approvals, rate limits, bounds, audit and target validation remain active. Only UI Automation retains necessary main-thread startup prewarming. Screen samples are still consent-limited local observations. No claim that every tool, Windows capture, network, or external model speeds up by these ratios.

Portable Windows Desktop uses two adjacent onedir binaries with separate runtime directories. Extract the whole ZIP and start AiPC.exe; don't move either exe without its runtime directory. The standalone console onefile artifact is still supported for installations. The portable layout avoids costly onefile decompression on each startup.

Native WebView2 source harness verified initial page admission, status/checks roundtrip and MCP SDK diagnostics rendering; repeated/other navigations are denied. JS regression tests 2/2.
