# Which coding clients can use AiPC?
This offline catalog answers two different questions: **is this a development client?** and **do we know its configuration format for a local AiPC server?** It does not detect installation, connect to clients, or execute third-party skills.

## Reading the evidence
The snapshot contains **63 product/harness entries**: 23 document-verified local stdio formats, 9 more clients with documented MCP but no generated config, and 31 discovery-only entries. VS Code has two separate config dialects. This is not a claim that 63 IDEs were tested.
* `verified-config`: an upstream reference describes this dialect and location; examples are structurally tested here, not certified in the vendor application.
* `documented`: upstream mentions MCP. A location, version or exact dialect is still missing, so we do not generate anything.
* `discovered`: development client only; no native MCP, transport or compatibility assertion. A cloud IDE is not a bridge back to your machine.
* `lifecycle`: status of the referenced edition, independent of config evidence. `unverified` means no lifecycle assertion; archived/legacy entries may work only in existing installs. Unknown IDs are never guessed.

## Use it
In Studio choose a client to see its source and a **preview**, or use:
```text
python -m aipc.client_registry list copilot --limit 8
python -m aipc.client_registry show vscode-local
python -m aipc.client_registry preview codex --profile developer
```
Only `developer` (pure diagnostics) and `workspace` (developer tools plus bounded, selected-workspace utilities) can be exported. A config snippet is inert. Decide whether to merge it yourself, without replacing unrelated configuration, and approve/deny in your usual client controls. AiPC does not read IDE config files, detect running agents, install skills, change policy, set environment variables or send the directory to the model. Studio preferences do not change a running server. Actual tools are negotiated via MCP initialization and listing for the profile the user started.

A portable release uses its own absolute neighboring **AiPC-Core.exe**; a missing companion returns an error, not a PATH search. Source uses the running Python executable and `-m aipc ...`. Install the source package into that interpreter when using from another working directory. For static previews only, an explicit absolute native AiPC binary or trusted `aipc` console entry is accepted. Paths may contain spaces and non-ASCII text. Config values are escaped as JSON or TOML; they are not shell commands. There is no model identifier, credential, tool grant or environment-variable expansion in generated configurations.

## Why formats differ
| Product / harness | Location / format |
|---|---|
| [Codex](https://developers.openai.com/codex/mcp/) | Trusted project `.codex/config.toml`, table `[mcp_servers.aipc]` |
| [Claude Code](https://code.claude.com/docs/en/mcp), [Cursor](https://cursor.com/docs/mcp) | JSON `mcpServers`; filenames differ: `.mcp.json` vs `.cursor/mcp.json` |
| [VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) | Portable `.mcp.json`: `mcpServers/type=local`. Editor-local harness `.vscode/mcp.json`: `servers/type=stdio` |
| [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) | Portable project `.mcp.json`; organization policy may disable MCP |
| [Devin Local](https://docs.devin.ai/cli/extensibility/mcp/configuration) | Current local override `.devin/mcp_config.local.json`; not a generic promise about older Windsurf installs |
| [JetBrains AI Assistant](https://www.jetbrains.com/help/ai-assistant/mcp.html) | Paste the local server entry in the AI Assistant MCP settings; separate from starting the IDE's own MCP server |
| [OpenCode](https://opencode.ai/docs/mcp-servers/), [Kilo CLI](https://kilo.ai/docs/automate/mcp/using-in-cli) | Both use argv arrays but different nesting; use the exact client/edition |
| [Zed](https://zed.dev/docs/reference/all-settings), [Amp](https://ampcode.com/docs/customize/mcp) | Different setting keys: `context_servers` vs literal `amp.mcpServers` |
| [Roo Code](https://github.com/RooCodeInc/Roo-Code) | Archived historical format, not a recommendation to install |

Each entry in [the bundled catalog](../aipc/client_registry.json) includes a first-party docs/product URL (and optional further official references). Discovery lists [Awesome AI Coding Tools](https://github.com/launchapp-dev/awesome-ai-coding-tools) and [Awesome AI Coding All-in-One](https://github.com/xd3an/awesome-ai-coding-all-in-one) were useful for names. [AgenticSkills](https://agenticskills.io/) is a skill directory, not evidence that a particular IDE accepts local MCP. No skills or config payloads were imported from these catalogs. Format coverage is version-specific; inspect the linked vendor documentation when it changes.

## Small offline API
`list_clients(query="", *, limit=20, offset=0)` returns a page of compact rows and next offset. `client_info(client)` returns exact-match metadata including vendor link. `preview_client_config(client, *, executable=None, profile="workspace")` returns JSON/TOML text only for a documented format, otherwise a reason. Missing/bad data fails closed. Cached static metadata is never assembled into a model prompt automatically.

## First run and installation
Opening the legacy CLI menu initializes only AiPC's own configuration; it no longer calls the installer, requests UAC, modifies IDEs, or generates generic sample files. Installation remains under Service > Install and the explicit standalone CLI install command. The graphical Studio launcher and stdio server are separate entry points; viewing a client card starts neither installation nor an MCP connection.
