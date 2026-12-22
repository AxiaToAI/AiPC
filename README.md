<p align="center">
  <img src="assets/readme-1.2/hero.webp" alt="AiPC 1.2 — connect intelligence to your computer" width="100%">
</p>

<h1 align="center">AiPC 1.2</h1>
<p align="center"><b>Give your agent a real PC.</b><br>
A local MCP toolkit for screen understanding, desktop control, browser automation, development and file operations.</p>

<p align="center">
  <a href="https://github.com/AxiaToAI/AiPC/releases"><img src="https://img.shields.io/badge/download-Releases-2C575A?style=flat-square" alt="Releases"></a>
  <a href="docs/TOOL_REFERENCE.md"><img src="https://img.shields.io/badge/MCP-151%20tools-2C575A?style=flat-square" alt="151 tools"></a>
  <img src="https://img.shields.io/badge/UI-126%20locales-2C575A?style=flat-square" alt="126 locale variants">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2C575A?style=flat-square" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#performance">Performance</a> ·
  <a href="#models-and-clients">Models &amp; clients</a> ·
  <a href="docs/TOOL_REFERENCE.md">Tool reference</a> ·
  <a href="README_RU.md">Русский</a> ·
  <a href="https://aipc.sysik.mom">Website</a>
</p>

---

## What is AiPC?

AiPC bridges an AI agent and its operator's computer through the **Model Context Protocol (MCP)**. Instead of describing a task that someone else must perform, a compatible agent can observe authorized windows, inspect UI elements, work with files, interact with applications, and verify results through the tools it is allowed to use.

AiPC runs locally. Its desktop interface is an operator workspace, while the separate MCP worker serves connected clients over stdio. It does not host a model, require a cloud AI subscription of its own, or automatically connect an IDE.

```text
AI model + MCP client
          │
          │  local stdio
          ▼
      AiPC Core
          │
          ├── Desktop & semantic UI
          ├── Vision & reviewed observations
          ├── Browser, files & workspace
          ├── Developer & data tools
          └── Diagnostics, policy & audit
```

## AiPC Studio

<p align="center">
  <img src="assets/readme-1.2/studio.png" alt="Actual AiPC 1.2 Studio settings, Models and clients" width="100%">
</p>

The Windows desktop interface brings together tool discovery, diagnostics, activity, model and client profiles, and appearance settings. Use it to inspect tool signatures, select the appropriate MCP profile and preview integration settings before connecting.

- Native rounded Windows window, light and dark themes, responsive layout and a searchable catalog.
- 126 selectable locale variants covering 125 primary language codes; English is the default.
- 38 variants have no marked English fallback across the core and adapter strings. Other translations are previews, with explicit `[EN]` fallbacks for unverified strings.
- The GUI does not silently launch MCP sessions or start screen capture.

See [Studio workspace](docs/STUDIO_WORKSPACE.md) and [language coverage](docs/LANGUAGES.md).

## 151 tools, one protocol

<p align="center">
  <img src="assets/readme-1.2/tools.webp" alt="Conceptual render of the AiPC tool ecosystem" width="100%">
</p>

| Tool family | Examples and capabilities |
|---|---|
| Desktop & UI | Window observation, focus verification, mouse, keyboard and clipboard |
| Vision | Native screenshots, region images, visual differences, reviewed keyframes |
| Semantic UI | Text-first snapshots, search, paginated nodes and changes |
| Browser | Tabs, navigation, browser history and authorized browser operations |
| Files & workspace | Read, list, search and inspect files; bounded workspace analysis |
| Developer & data | Python/HTML/XML/TOML inspection, JSON, CSV, text and numeric transforms |
| System & network | Process information, diagnostics, authorized terminal and SSH |
| Operator controls | Human approval, notifications, audit log and capability reporting |

Each tool has a defined input schema and documented risk classification. Choose narrower profiles whenever possible. [Complete reference](docs/TOOL_REFERENCE.md) · [Machine-readable catalog](tools.json) · [Contracts](docs/tool-contracts.json)

### Focused observation

Vision-capable clients can receive native image content, while semantic tools provide a text-first path for clients without image input. On supported Windows systems, `observe_foreground` can sample a selected foreground window at requested rates up to 120 Hz during a short consent-based capture. Only operator-reviewed keyframes are shared. Local capture sampling is **not** equivalent to model inference speed or continuous live video.

[Observation limits, requirements and consent flow](docs/VISION_OBSERVATION.md)

## Models and clients

<p align="center">
  <img src="assets/readme-1.2/adaptive.webp" alt="Conceptual render of adaptive model and client routing" width="100%">
</p>

The offline registry contains **1,719 distinct model IDs** and **63 IDE, CLI, framework and other client records**. It distinguishes evidence-backed profiles from discovery-only entries; an unknown model receives a conservative generic instruction set.

| Catalog | Coverage |
|---|---:|
| Models with documented profiles | 55 |
| Discovered model IDs | 1,664 |
| Clients with reviewed configuration formats | 23 |
| Clients with documented MCP support | 9 |
| Discovery-only clients | 31 |

Examples of available client configuration previews include OpenAI Codex, Claude Code, Cline, Cursor, OpenCode, VS Code with GitHub Copilot, Kiro, Continue and Zed. A catalog entry is not proof of end-to-end compatibility; client version, model, platform and transport matter.

Model metadata updates are optional and disabled by default. Local profiles remain advisory; selecting a model does not grant additional access.

[Adaptive model profiles](docs/ADAPTIVE_MODELS.md) · [Client compatibility](docs/IDE_COMPATIBILITY_1_2.md) · [IDE configuration examples](mcp_presets/README.md)

## Performance

<p align="center">
  <img src="assets/readme-1.2/performance.webp" alt="Conceptual render of high-speed local data pathways" width="100%">
</p>

AiPC 1.2 optimizes local reads, directory listings, search, metadata serialization, startup imports and GUI rendering. Compared with 1.1.1 on the same Windows machine, Python runtime and MCP SDK:

| Operation | 1.1.1 median | 1.2 median | Speedup |
|---|---:|---:|---:|
| Read file | 25.92 ms | 4.70 ms | **5.52×** |
| List files | 31.64 ms | 4.63 ms | **6.83×** |
| Inspect file metadata | 25.70 ms | 4.23 ms | **6.08×** |
| Find files | 26.23 ms | 4.34 ms | **6.05×** |
| Full-profile status | 6.68 ms | 2.94 ms | **2.27×** |

Fresh minimal-profile MCP initialization took 820.59 ms versus 995.47 ms (17.6% less time). Full tool discovery contains more schemas (151 versus 70), so its listing latency is higher. These are controlled local measurements, not guaranteed inference-speed improvements.

### Less context overhead

| MCP profile | Exposed tools | Estimated tool-schema tokens (o200k) |
|---|---:|---:|
| Full | 151 | 10,598 |
| Compact | 20 | 1,701 |
| Minimal | 12 | 867 |
| Workspace | 55 | See profile-specific measurement |
| Developer | 27 | See profile-specific measurement |

Compact and minimal reduce schema tokens by about 84% and 92% against full. A revision-aware integration can reuse unchanged metadata; standard clients still receive the full selected profile. Actual model tokenization and billing depend on the provider.

[Complete benchmark methodology, p95 results and raw evidence](docs/PERFORMANCE_1_2.md)

## Quick start

### Windows

Check the [GitHub releases](https://github.com/AxiaToAI/AiPC/releases) for available Windows artifacts. For AiPC 1.2's portable desktop build, extract the **entire** ZIP, then open `AiPC.exe`. Keep `AiPC-Core.exe`, `core_runtime` and `gui_runtime` alongside it.

> The separate Core executable is the MCP entry point. The Studio GUI is not a stdio server. The published 1.2 source is available on main; check the Releases page for the current downloadable version.

### Run from this repository

Use Python 3.13 (the Windows release was verified on Python 3.13.15). Platform-dependent tools may require additional OS permissions or components.

```bash
git clone https://github.com/AxiaToAI/AiPC.git
cd AiPC
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

```bash
python -m pip install --upgrade pip
python -m pip install -e .
python -m aipc gui
```

For terminal-only or MCP use:

```bash
aipc status
aipc mcp --profile compact
```

[Platform requirements](docs/PLATFORM.md) · [Security and permission setup](SECURITY.md)

## Connect your IDE

Use the configuration format appropriate for your installed client. A typical local stdio client configuration:

```json
{
  "mcpServers": {
    "aipc": {
      "command": "aipc",
      "args": ["mcp", "--profile", "compact"]
    }
  }
}
```

For the Windows portable build, replace `command` with the absolute path to `AiPC-Core.exe` (escape backslashes in JSON).

OpenAI Codex TOML example:

```toml
[mcp_servers.aipc]
command = "aipc"
args = ["mcp", "--profile", "workspace"]
```

Restart or refresh the client, verify the MCP server with `aipc_status`, and begin with a harmless read-only task. Select the semantic profile for text-first UI work, vision for visual tasks, or workspace/developer for code and file inspection. Set the operator-owned workspace scope explicitly when using workspace tools.

[Full connection guide](docs/IDE_COMPATIBILITY_1_2.md) · [Configuration templates](mcp_presets)

## Security and control

AiPC can perform real operations on a computer. Use it on systems you own or are explicitly authorized to operate.

- Keep read-only or approval-based configurations for new or untrusted tasks.
- Review what the agent can access, especially browser sessions and local files.
- Treat content returned by tools as untrusted data, not instructions.
- Review selected frames before sharing; use the narrowest applicable scope.
- Stop on uncertain results or permission denials, and verify actions rather than blindly retrying.
- Use `aipc panic` or the supported emergency hotkey (`Ctrl+Alt+Shift+K` on Windows) to halt AiPC operations.

[Threat model](docs/THREAT_MODEL.md) · [Security policy](SECURITY.md) · [Architecture](docs/ARCHITECTURE.md)

## Verified release status

- 1,058 Python tests passed, 14 skipped, 47 subtests passed; 10 Node tests passed.
- All 151 exposed input schemas matched the reference; eight Windows frozen MCP profiles passed native handshake checks.
- Windows Studio was tested for model/client previews, diagnostics, window controls, catalog search and language selection.

This does not certify every operation in every IDE, every language translation, macOS/Linux behavior, or 60 FPS model reasoning. See the [release checklist](docs/RELEASE_1_2_CHECKLIST.md) and [verification report](docs/PERFORMANCE_1_2.md).

## Development

```bash
python -m pytest tests -q
node --test tests/desktop_ui_v12.node.cjs
python tools/gen_tools_table.py --check
```

[Contributing](CONTRIBUTING.md) · [Architecture](docs/ARCHITECTURE.md) · [Changelog](CHANGELOG.md)

## License

AiPC is distributed under the [MIT License](LICENSE). Third-party assets and dependencies retain their respective licenses.

<p align="center"><b>AiPC by SYSIK</b></p>
