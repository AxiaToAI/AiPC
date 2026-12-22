# Static examples only
These are **not installers**. Do not copy the whole folder into an IDE or replace existing configuration. For the correct absolute executable, choose the client in **AiPC Studio → Models & clients** (or run `python -m aipc.client_registry preview CLIENT`). No IDE settings are read or written by preview. An explicit local operator action is required to use it.
 
Static samples here intentionally say `aipc`: use them only when that console entry point is installed and trusted. For a portable release, use the generated absolute path to the adjacent **AiPC-Core.exe**, not AiPC.exe. With a source checkout, use an environment with AiPC installed or importable from the host's working directory. Every functional example selects the narrow `workspace` profile; `developer` is also available.
 
**VS Code:** `vscode.json` targets editor-local `.vscode/mcp.json` (`servers`, stdio). `vscode-portable.json` targets the current shared Copilot `.mcp.json` (`mcpServers`, local). They are not interchangeable. `windsurf.json` targets current Devin Local, not all older Cascade versions. `continue.json` is the documented standalone JSON form; the old YAML stub is intentionally empty.
 
Some old filenames contain an empty object, not a purported integration. For Aider, Amazon Q, arbitrary Neovim plugins, TRAE and goose, use the catalog's exact product, status and vendor link rather than importing an unverified example. No packages, skills, secrets, shells or tunnels are required or generated. See [client formats](../docs/client-compatibility.md).
