# AiPC 1.2 Adaptive: measured MCP transport

Windows; CPython 3.13.15 and MCP SDK 1.30.0. All rows use actual stdio ClientSession requests. The v1.1.1 comparison used git tag commit 71165e226db2980fba3990703645b66efdc7439e. Rounded and Adaptive were isolated source-only checkouts with no pre-existing project .pyc, no writeback; stdlib and dependencies were common. Seven fresh processes per condition, mirrored order, eight warm samples per process (56 per operation). p95 is nearest rank. First process initialize is not a reboot or physical cold disk. These numbers are not GUI launch times. Small differences are scheduling noise, not guaranteed improvements.

## Results: median / p95 milliseconds

| Checkout / profile | Tools | Process + initialize | First tools/list | Warm tools/list | Status | Catalog 5 descriptions | Safe Python AST | Short revision |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v1.1.1 / full | 70 | 1132.350 / 1308.516 | 5.133 / 6.016 | 4.333 / 5.130 | 7.207 / 9.093 | n/a | n/a | n/a |
| v1.1.1 / minimal | 12 | 1065.905 / 1152.743 | 3.202 / 3.996 | 2.669 / 3.220 | 7.253 / 8.171 | n/a | n/a | n/a |
| rounded / full | 151 | 1020.270 / 1129.930 | 7.908 / 9.361 | 6.987 / 8.388 | 4.265 / 4.852 | 4.081 / 5.128 | 4.108 / 4.769 | n/a |
| rounded / minimal | 12 | 899.195 / 971.223 | 3.102 / 3.559 | 2.645 / 3.397 | 4.315 / 5.004 | n/a | n/a | n/a |
| rounded / compact | 20 | 919.397 / 1026.347 | 3.591 / 3.914 | 2.804 / 3.383 | 4.092 / 4.487 | 4.017 / 4.378 | n/a | n/a |
| adaptive / full | 151 | 1026.921 / 1085.274 | 8.526 / 10.840 | 6.387 / 7.715 | 4.176 / 4.686 | 3.996 / 4.488 | 4.029 / 5.040 | 2.166 / 2.886 |
| adaptive / minimal | 12 | 915.859 / 971.834 | 2.894 / 3.414 | 2.491 / 2.931 | 4.178 / 4.881 | n/a | n/a | 2.139 / 2.848 |
| adaptive / compact | 20 | 961.127 / 993.800 | 3.772 / 4.269 | 2.879 / 3.472 | 4.270 / 5.460 | 4.165 / 5.025 | n/a | 2.143 / 2.629 |

## Relative differences: Adaptive vs. Rounded, exact same schemas

Negative means less wall time; these are not blanket claims about unrelated tool runtimes.

| Profile | Operation | Median change | p95 change |
|---|---|---:|---:|
| full | process_and_initialize | +0.7% | -4.0% |
| full | tools_list_first | +7.8% | +15.8% |
| full | tools_list_warm | -8.6% | -8.0% |
| full | status | -2.1% | -3.4% |
| full | catalog_read | -2.1% | -12.5% |
| full | safe_syntax | -1.9% | +5.7% |
| minimal | process_and_initialize | +1.9% | +0.1% |
| minimal | tools_list_first | -6.7% | -4.1% |
| minimal | tools_list_warm | -5.8% | -13.7% |
| minimal | status | -3.2% | -2.5% |
| compact | process_and_initialize | +4.5% | -3.2% |
| compact | tools_list_first | +5.0% | +9.1% |
| compact | tools_list_warm | +2.7% | +2.6% |
| compact | status | +4.3% | +21.7% |
| compact | catalog_read | +3.7% | +14.8% |

## What changed
Only the frozen profile's published SDK descriptors are reused on the wire. In-process Python callers get detached copies. Server instances do not share profile caches. Permission checks, actual tool results, approval state, screen contents and caller queries are not cached. SDK error conversion and request/response semantics are unchanged. Identical profile tool lists stayed byte-for-byte identical, including the complete input/output-schema records. Startup and first full list were NOT uniformly faster; see the results.

Clients that keep the complete published list from a previous connection may read **aipc://metadata/v1/schema-revision** after initializing. Compare the returned profile, format, SHA-256 and length against your last canonical MCP tools/list result. On change, fetch the new list before use. If the resource is missing or cannot be read, use standard tools/list. A matching digest is not a security guarantee, authentication or permission grant. Resources/prompts cannot install themselves into a client.

For a host that cannot implement revision checks, select the smallest adequate local profile instead. On the first connection you still need complete schemas. tools/list is 49,376 UTF-8 bytes / 10,598 o200k or 10,306 cl100k tokens for full; 7,562 / 1,701 / 1,649 for compact; 3,864 / 867 / 840 for minimal. The full short revision response is 266 bytes / 94 / 93. These local tokenizer counts apply to exactly the compact MCP result JSON; they exclude JSON-RPC envelope, host formatting, provider template and do not estimate billing for every model. Original v1.1.1 full publishes 70 tools, not 151; only minimal is a matching 12-name baseline.

## Coverage and limits
All 151 published input schemas matched the existing tool reference, all 151 reject unknown arguments over real stdio, and every refusal was checked before dispatch. [Per-tool timings](benchmarks/adaptive/151-invalid-input.json) give 20 samples per version per tool: they measure only rejection of an unknown argument. Actual safe AST and public metadata calls are timed above. We did not perform a full cycle of all tools on an actual personal machine; destructive actions, uploads, credentials, private screen/audio, and across-IDE/model behavior were not benchmarked. Nearest-rank p95 for seven startup samples is the sample maximum.

[Raw protocol](benchmarks/adaptive/protocol.json) · [Local token counts](benchmarks/adaptive/schema-tokens.json) · [1.1.1 token counts](benchmarks/adaptive/v1.1.1-schema-tokens.json).
Run tools/bench_protocol_v12.py, tools/bench_contract_matrix.py, and (using optional QA-only tiktoken) tools/measure_schema_tokens.py against trusted local source trees. Never point the contract matrix at an untrusted, older or permissive server.
