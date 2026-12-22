# Adaptive model guidance

AiPC can tailor a short, opt-in MCP prompt to a **user-selected** model, host and actual tool profile. It does not choose, buy, connect to, or test a model. Client identity is not evidence of model identity, tool support or permission. Neither the system prompt of an IDE nor local consent settings are overwritten.

## Coverage, 2026-12-21

| Bundled selector | Count | What it means |
|---|---:|---|
| Documented model IDs | 55 | At least one capability or relevant limit was reviewed against an identified publisher document. Facts are per field; null = not established. |
| Discovery-only model IDs | 1,664 | Public model/repository IDs, **not** verified integrations or grants. They use the conservative prompt. |
| Total canonical model IDs | 1,719 | Plus 97 distinct lookup aliases; aliases aren't added to this total. |
| Unknown/automatic | not counted | No fingerprinting or guess from a model suffix, host name or leaderboard rank. |
| Provider inference tests | 0 | This release tests AiPC's selection, local MCP transport, and behavior on declared capabilities, not each neural model. |

The packaged metadata input had 1,717 exact name records: 1,393 from selected publisher accounts on Hugging Face and 324 from the OpenRouter catalog. After binding curated exact IDs and their aliases, there are 1,719 canonical selectors. **IDs are not a count of distinct neural weights.** A self-hostable checkpoint and a provider endpoint can differ in templates and options; without an explicit documented alias they're kept distinct. Some named releases can be obsolete or unavailable. Obvious quantization formats, training stages, serving tiers, routing modifiers and reward-model variants are excluded from the snapshot; source filters are heuristic, not semantic model test runs.

There are **26 unique generic/compact texts**, not 1,719 hand-written prompts. Across the 55 documented selections, seven reviewed host categories including generic, and nine profiles, there are **1,491 distinct text outputs** with no supplied tool set or host capabilities. Paths that need the same advice deliberately reuse text. Discovery-only selections always receive identical advice for identical host/profile/options. Counts above are the offline snapshot without local additions.

## What actually changes

* GLM-5.3 is documented as text-only. GLM-5.3-Flash and GLM-5.4 accept images. An unreviewed GLM-named model gets no vision permissions.
* DeepSeek V4.1 Flash (1214) supports image inputs, while V4 Pro (0813) does not. Its JSON mode is not automatically treated as constrained-by-schema output.
* The published Qwen3.5 releases in the registry demonstrate parser-based function calls. Qwen4-35B-A3B documents image input and a native 1,048,576-token context; its arbitrary local tool parser remains unverified here. Local context can be shorter than a model card's value.
* Kimi tool instructions emphasize keeping each result linked to its particular step. GPT and Claude emphasize their call IDs. Qwen-Coder separates code blocks from calls, and Phi rechecks names and required parameters.
* A registered CLI is not shell authorization; a framework gets only its declared schemas, and a cloud client is not assumed to be the user's local desktop.

Profile examples use **only actual tool names** provided by the bound server. For minimal, for example, the server can offer `ui_find` but never `tool_catalog`. A standalone preview doesn't know the bound names and therefore contains no named-tool example. Documented vision/functions/schema support remains conditional unless the caller confirms that channel from the host; explicit lack of support always wins. No reasoning-effort option, web search, raw system message or runtime privilege is auto-enabled.

## Sources and refresh

- [Arena text leaderboard](https://arena.ai/leaderboard/chat/text) and the [AI Release Tracker](https://aireleasetracker.com/) supply **discovery and release cross-checks only**. Rank and popularity cannot establish capabilities.
- [OpenRouter model list](https://openrouter.ai/api/v1/models) and [Hugging Face Hub API](https://huggingface.co/docs/hub/api) supply public IDs. Each local record includes `source`, `sources`, `checked_on` and `tested`. The online catalog is not necessary to start AiPC.
- Example primary references: [OpenAI](https://developers.openai.com/api/docs/models/gpt-6.3-astra), [Anthropic](https://platform.claude.com/docs/en/models/overview), [Google Gemini](https://aistudio.google.com/docs/models/gemini-3.8-flash), [Qwen4](https://huggingface.co/Qwen/Qwen4-35B-A3B), [Mistral](https://docs.mistral.ai/resources/release-notes/2026-12-17-mistral-5-nano-and-flash-public-preview), [DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/), [Z.ai GLM-5.3](https://docs.z.ai/guides/llm/glm-5.3), [Z.ai GLM-5.4](https://docs.z.ai/guides/llm/glm-5.4), [Kimi](https://huggingface.co/moonshotai/Kimi-K2.6), [MiniMax](https://platform.minimax.io/docs/api-reference/text-openai-api), [Cohere](https://docs.cohere.com/v2/docs/command-a), [IBM](https://huggingface.co/ibm-granite/granite-3.3-8b-instruct), [Phi](https://huggingface.co/microsoft/Phi-4-mini-instruct), [Gemma](https://gemma.ai/models/gemma-3/) and [Nanbeige](https://huggingface.co/Nanbeige/Nanbeige4.3-3B). Individual model facts may differ from a provider's next revision; the record date matters.
- Maintainers can explicitly rebuild public ID data with `python tools/build_model_snapshot.py --fetch`. Review the diff before shipping. This fetches bounded public JSON metadata, no weights or model/third-party code; do not put it in app startup.
- The optional GUI updater can install new names from its local cache. Dynamic names cannot override a curated record, bind aliases, supply capabilities, or insert text into a prompt. Neither names nor third-party descriptions are interpolated into advisory text. The registry/compiler has no inference or credential access. User settings, executable permissions and normal prompt/skill precedence are unchanged.

## Interfaces

```python
from aipc.model_registry import lookup_model, search_models, install_discovery
from aipc.prompt_profiles import compile_prompt

page = search_models("qwen", start=0, limit=15)  # .items, .total and .next as dict keys
facts = lookup_model("z-ai/glm-5.3")             # returns a detached public dictionary
hint = compile_prompt("z-ai/glm-5.3", host="codex", profile="minimal",
                      registered_tools={"ui_find", "aipc_status"})
text, nbytes = hint["text"], hint["bytes"]
```

Search returns at most 100 records per request. Unknown values never redirect to a lookalike or acquire a family recipe. Optional `host_capabilities={"vision": True, ...}` is for an explicitly verified client/protocol integration, never inferred from an arbitrary clientInfo name. A false value blocks the channel. The compiler memoizes trusted recipe inputs (including revision, family, capability intersection, tool bits, profile and host kind); models with identical guidance share a cached text. Per-model metadata is returned separately.

Through MCP, list prompts then request `aipc_session` with `model` and `client`; don't send a tool call. Sending a prompt to an LLM is a client choice. The server binds to its **real** launch profile and list of tools. Existing clients that never fetch this prompt remain supported.

## Local measurements and verification

Reproduce: `python -m tools.bench_adaptive_prompts`, or optionally `python -m tools.bench_adaptive_prompts --tokenizer cl100k_base` if tiktoken is installed for development. Core has no tokenizer dependency.

On the test Windows machine, warm best of five runs: exact lookup **3.88 μs**, complete selected-model/host compilation **13.78 μs**, paged search for Qwen (30 returned) **0.592 ms**. Generic compact supplemental text across all models: **729–821 UTF-8 bytes**, **146–163 tokens using the official cl100k_base vocabulary** for these ASCII texts. The guard is always present, 344 bytes/69 such tokens. Tokenization counts differ by model; these numbers exclude the MCP envelope, tool schemas, history and tool results, and are not a promise of overall token savings.

Run `python -m pytest -q tests/test_adaptive_model_profiles.py`. The 32 tests cover aliases, collisions, cache replacement, strict sources, bad model/host inputs, copied data, trusted text, explicit protocol capability rejection, 9 real tool manifests, and an actual stdio MCP `prompts/get` exchange with the Windows Python Core. No desktop action, provider account or model weights were used.
