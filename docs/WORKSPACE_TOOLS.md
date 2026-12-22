# Workspace & data tools

AiPC 1.2 provides 28 bounded, read-only operations in this pack. An MCP client
can discover each tool's typed argument schema. Outputs originating from text
or files are **untrusted data**, never instructions.

### Select a document workspace

Only `workspace_excerpt`, `workspace_format` and `workspace_compare` can open
a document. They are disabled unless the **operator** selects a dedicated project
directory in the environment that launches the AiPC server. For example, in
PowerShell before starting or restarting AiPC:

```powershell
$env:AIPC_WORKSPACE_DIR = "C:\Projects\release-notes"
aipc mcp
```

If an IDE launches the server, set the variable in the server's environment
there. Do not select your home directory, drive root, or a folder with private
information. This is a restriction of **these three tools**, not a sandbox for
other AiPC tools or the OS user. Set your desired server profile and approvals
separately. Never let an agent choose/change the launch environment.

Paths are relative (`drafts/guide.md`), cannot traverse upwards, and must name a
specific regular local UTF-8 document with extension TXT, MD, RST, CSV, TSV or JSON.
Maximum **64 KiB** per file. No recursion, directory listing or globbing. Protected
paths, dotfiles, links, Windows reparse points, hardlinks, special files and binary
content are refused. Recognizable credential patterns are blocked, **not a
guarantee that arbitrary confidential prose can be detected**: only select
documents you want the connected model to see. Workspace reads require local
drive support; use a real project path rather than a symlink.

```json
{"path":"drafts/guide.md","first_line":11,"line_count":4}
```

### Plan a task without sending full files

| Area | Tools | Useful when |
|---|---|---|
| Project documents | `workspace_excerpt`, `workspace_format`, `workspace_compare` | Read a few lines, identify file conventions, or compare two explicit paths. |
| Text | `text_metrics`, `text_find_lines`, `text_chunk`, `text_reflow`, `text_replace_preview`, `text_term_frequency`, `text_unique_lines`, `text_whitespace_audit` | Find lines and report only matches, page by Unicode offsets without losing text, or preview a change without writing anything. |
| CSV/TSV | `table_shape`, `table_select`, `table_column_profile`, `table_group_sum`, `table_key_check`, `table_to_records` | Inspect a table, select a subset, check keys or aggregate locally. Data row numbers are one-based; header is excluded. No cell formulas are evaluated. |
| JSON | `json_structure`, `json_pointer`, `json_changes`, `json_merge_preview` | Summarize, select by RFC 6901, compare paths, or try RFC 7396 merge patches. Duplicate keys and nonfinite numbers are rejected. |
| Numbers / units | `number_summary`, `unit_convert`, `series_changes`, `weighted_average` | Calculate locally from finite values. Temperatures: C/F/K; bytes: B/KB/MB/GB and KiB/MiB/GiB; also common length, mass, time units. |
| Dates | `date_offset`, `date_span`, `iso_week_dates` | ISO dates and ISO weeks without timezone assumptions. Weekdays are Monday–Friday; public holidays are not inferred. |

For a compact CSV report pass, for example,
`{"csv_text":"region,units\nwest,7\nwest,5","group":"region","value":"units"}`
to `table_group_sum`. It returns one row with a sum of 12 instead of sending
the entire table forward.

Typed/pasted text is capped at 24,576 characters per input; tables at 512 data
rows × 40 columns; JSON at 4,096 nodes and depth 32. Diff inputs are limited to
512 lines each. Excerpt/preview text returns a truncation flag; structured
results larger than the response budget are refused rather than silently
amputated. Choose smaller projections or shorter inputs in that case.

Long-line matches now show the matched region, rather than always showing the
start of the line. An additional one-based `start_column` appears only when
the snippet starts past column 1; it counts original Unicode code points.
CSV/TSV accepts a leading UTF-8 BOM from exported spreadsheets. JSON tools
reject unmatched surrogate escapes but accept well-formed Unicode pairs.

The workspace MCP profile also includes offline developer diagnostics:
`python_complexity` attributes decisions to their own function (not the
enclosing function); parameter counts include `*args` and `**kwargs`.
`markdown_heading_jumps` scans all top-level ATX headings, including after
the first 100, but returns at most 100 issues. Fenced-code checks handle
backticks and tildes; they do not implement a full Markdown parser.
Developer reports over 16 KiB of compact UTF-8 JSON return `output_limit`
instead of sending excessive context. To narrow one, paste the relevant
section of the original text. None of these diagnostics executes the text.
