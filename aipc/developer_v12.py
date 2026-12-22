"""Bounded, offline developer analysis. Never executes supplied code or reads paths."""
from __future__ import annotations

import ast
import collections
import functools
import html.parser
import io
import json
import re
import tokenize
import xml.etree.ElementTree as ET

MAX_TEXT = 100_000
MAX_ITEMS = 100
MAX_REPLY_BYTES = 16_384
_INVALID_SCALAR = re.compile(r"[\ud800-\udfff]")

def _check(text: str) -> str:
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError(f"Expected text of at most {MAX_TEXT} characters")
    if not text.isascii() and _INVALID_SCALAR.search(text):
        raise ValueError("Invalid Unicode text")
    return text

def _fail(exc: Exception) -> dict:
    # Parse diagnostics can contain actual input text; omit it.
    out = {"ok": False, "reason": "invalid_input", "error": type(exc).__name__}
    if hasattr(exc, "lineno") and exc.lineno is not None:
        out["line"] = exc.lineno
    if hasattr(exc, "offset") and exc.offset is not None:
        out["column"] = exc.offset
    elif isinstance(exc, ET.ParseError) and hasattr(exc, "position"):
        out["line"], offset = exc.position
        out["column"] = offset + 1
    return out

def _tree(text: str) -> ast.Module:
    return ast.parse(_check(text))

def _list(items: list) -> dict:
    return {"ok": True, "count": len(items), "items": items[:MAX_ITEMS],
            "truncated": len(items) > MAX_ITEMS}


_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@functools.lru_cache(maxsize=128)
def _body_fields(cls):
    # Only Python's standard AST classes, never caller text or parsed trees.
    return tuple(name for name in cls._fields if name in {"body", "orelse", "finalbody", "handlers", "cases"})


def _statements(tree):
    """Breadth-first statement/handler/case traversal in ast.walk order.

    Expressions cannot contain a def, class, import, or except handler.
    Their subtrees may therefore be skipped for these inventories ONLY.
    A case/handler still has a body, which must be descended into.
    """
    pending = collections.deque((tree,))
    while pending:
        node = pending.popleft()
        yield node
        for field in _body_fields(type(node)):
            pending.extend(getattr(node, field))


def _arguments(args):
    yield from args.posonlyargs
    yield from args.args
    if args.vararg is not None:
        yield args.vararg
    yield from args.kwonlyargs
    if args.kwarg is not None:
        yield args.kwarg

def python_syntax(source: str) -> dict:
    """Check Python syntax without executing code."""
    try:
        _tree(source)
        return {"ok": True, "valid": True}
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return {**_fail(exc), "valid": False}

def python_definitions(source: str) -> dict:
    """Summarize function definitions with line ranges and argument counts."""
    try:
        nodes = [n for n in _statements(_tree(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        return _list([{"name": n.name, "line": n.lineno, "end": n.end_lineno,
                       "args": sum(1 for _ in _arguments(n.args)),
                       "async": isinstance(n, ast.AsyncFunctionDef)}
                      for n in sorted(nodes, key=lambda x:x.lineno)])
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return _fail(exc)

def python_classes(source: str) -> dict:
    """List Python classes and their direct method names."""
    try:
        nodes = [n for n in _statements(_tree(source)) if isinstance(n, ast.ClassDef)]
        return _list([{"name": n.name, "line": n.lineno,
                       "methods": [m.name for m in n.body if isinstance(m,(ast.FunctionDef,ast.AsyncFunctionDef))][:MAX_ITEMS],
                       "base_count": len(n.bases)} for n in sorted(nodes,key=lambda x:x.lineno)])
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return _fail(exc)

def python_imports(source: str) -> dict:
    """Inventory static Python imports; does not import any modules."""
    try:
        rows = []
        for n in _statements(_tree(source)):
            if isinstance(n, ast.Import):
                rows.extend({"module": a.name, "alias": a.asname, "line": n.lineno} for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                rows.extend({"module": "."*n.level+(n.module or ""), "symbol": a.name, "alias": a.asname, "line": n.lineno} for a in n.names)
        return _list(sorted(rows,key=lambda x:x["line"]))
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return _fail(exc)

def python_complexity(source: str) -> dict:
    """Count branch-like AST nodes per function (approximate complexity)."""
    try:
        branches = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler, ast.comprehension, ast.Match)
        rows = []
        # Visit each node once. A nested function/class has its own scope:
        # its internal decisions must not inflate the enclosing function.
        pending = [(_tree(source), None)]
        while pending:
            node, owner = pending.pop()
            if isinstance(node, _FUNCTIONS):
                owner = {"name": node.name, "line": node.lineno, "branch_score": 1}
                rows.append(owner)
            elif isinstance(node, (ast.ClassDef, ast.Lambda)):
                owner = None
            elif owner is not None and isinstance(node, branches):
                owner["branch_score"] += 1
            pending.extend((child, owner) for child in ast.iter_child_nodes(node))
        return _list(sorted(rows,key=lambda x:(-x["branch_score"],x["line"])))
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return _fail(exc)

def python_documentation_coverage(source: str) -> dict:
    """Check whether public definitions have docstrings, without copying them."""
    try:
        nodes = [n for n in _statements(_tree(source)) if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and not n.name.startswith("_")]
        missing = [{"name":n.name,"line":n.lineno} for n in nodes if not ast.get_docstring(n)]
        return {"ok":True,"public_definitions":len(nodes),"documented":len(nodes)-len(missing),"missing":missing[:MAX_ITEMS]}
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return _fail(exc)

def python_duplicate_imports(source: str) -> dict:
    """Identify identical static imports repeated in the same lexical scope."""
    try:
        tree=_tree(source); dup=[]
        for scope in [tree]+[n for n in _statements(tree) if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))]:
            seen={}
            for n in getattr(scope,"body",[]):
                if isinstance(n,(ast.Import,ast.ImportFrom)):
                    key=ast.dump(n,include_attributes=False)
                    if key in seen: dup.append({"first_line":seen[key],"duplicate_line":n.lineno})
                    else: seen[key]=n.lineno
        return _list(dup)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return _fail(exc)

def python_token_summary(source: str) -> dict:
    """Count Python lexical token kinds without emitting token contents."""
    try:
        counts=collections.Counter(tokenize.tok_name[t.type] for t in tokenize.generate_tokens(io.StringIO(_check(source)).readline))
        return {"ok":True,"tokens":sum(counts.values()),"kinds":dict(counts)}
    except (tokenize.TokenError,IndentationError,ValueError,RecursionError) as exc:
        return _fail(exc)

_FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
_HEADING = re.compile(r"(#{1,6})(?:[ \t]|$)")


def _markdown_events(text):
    """Top-level ATX/fenced-code subset; never interprets markup or emits body content."""
    fence = None
    for line_num, line in enumerate(_check(text).splitlines(), 1):
        stripped = line.lstrip(" ")
        if not stripped or len(line) - len(stripped) > 3:
            continue
        if stripped[0] in "`~":
            match = _FENCE.match(stripped)
            if match:
                marker, info = match.groups()
                if fence is not None:
                    if marker[0] == fence[0] and len(marker) >= len(fence) and not info.strip(" \t"):
                        fence = None
                elif marker[0] != "`" or "`" not in info:
                    fence = marker
                    fields = info.split(maxsplit=1)
                    yield "block", line_num, fields[0][:40] if fields else "plain"
                continue
        if fence is None and stripped.startswith("#"):
            match = _HEADING.match(stripped)
            if match:
                yield "heading", line_num, len(match[1])
    if fence is not None:
        yield "unclosed", 0, None

def markdown_heading_jumps(text: str) -> dict:
    """Identify skipped heading levels outside fenced code blocks."""
    try:
        issues = []
        found = checked = previous = 0
        for kind, line, level in _markdown_events(text):
            if kind != "heading":
                continue
            checked += 1
            if level > previous + 1:
                found += 1
                if len(issues) < MAX_ITEMS:
                    issues.append({"line": line, "previous": previous, "level": level})
            previous = level
        return {"ok": True, "jumps": issues, "checked_headings": checked, "truncated": found > len(issues)}
    except ValueError as exc:
        return _fail(exc)

def markdown_fence_summary(text: str) -> dict:
    """Count Markdown fenced blocks by declared language and flag unclosed blocks."""
    try:
        langs = collections.Counter()
        unclosed = False
        for kind, _, value in _markdown_events(text):
            if kind == "block":
                langs[value] += 1
            elif kind == "unclosed":
                unclosed = True
        response = {"ok": True, "blocks": sum(langs.values()), "unclosed": unclosed}
        if len(langs) > MAX_ITEMS:
            shown = dict(langs.most_common(MAX_ITEMS))
            return {**response, "languages": shown, "other_blocks": response["blocks"] - sum(shown.values()), "truncated": True}
        return {**response, "languages": dict(langs)}
    except ValueError as exc:
        return _fail(exc)

class _HTMLSummary(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tags=collections.Counter();self.links=0;self.images=0;self.images_without_alt=0
    def handle_starttag(self,tag,attrs):
        self.tags[tag]+=1
        a=dict(attrs)
        if tag=="a" and "href" in a: self.links+=1
        if tag=="img":
            self.images+=1
            if "alt" not in a: self.images_without_alt+=1

def html_tag_inventory(source: str) -> dict:
    """Count HTML tags without loading scripts, links, or any network resource."""
    try:
        p=_HTMLSummary();p.feed(_check(source));p.close()
        return {"ok":True,"tags":dict(p.tags.most_common(MAX_ITEMS)),"total":sum(p.tags.values())}
    except (ValueError,RecursionError,AssertionError) as exc:
        return _fail(exc)

def html_accessibility_summary(source: str) -> dict:
    """Count HTML links, images and missing alt attributes without rendering."""
    try:
        p=_HTMLSummary();p.feed(_check(source));p.close()
        return {"ok":True,"links":p.links,"images":p.images,"images_without_alt":p.images_without_alt,
                "landmarks":{k:p.tags[k] for k in ("main","nav","header","footer","aside","section")}}
    except (ValueError,RecursionError,AssertionError) as exc:
        return _fail(exc)

def _xml(source: str) -> ET.Element:
    s=_check(source)
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b",s,re.I): raise ValueError("DTD and entities prohibited")
    return ET.fromstring(s)

def xml_validate(source: str) -> dict:
    """Check XML syntax with DTD/entities disabled; no network access."""
    try:
        _xml(source)
        return {"ok":True,"valid":True}
    except (ValueError,ET.ParseError,RecursionError) as exc:
        return {**_fail(exc),"valid":False}

def xml_structure(source: str) -> dict:
    """Count XML element types and maximum depth without emitting attribute values."""
    try:
        root=_xml(source); stack=[(root,1)]; count=collections.Counter(); depth=0
        while stack:
            n,d=stack.pop(); count[str(n.tag)[:120]]+=1; depth=max(depth,d)
            stack.extend((c,d+1) for c in n)
        return {"ok":True,"elements":sum(count.values()),"max_depth":depth,"tags":dict(count.most_common(MAX_ITEMS))}
    except (ValueError,ET.ParseError,RecursionError) as exc:
        return _fail(exc)

def toml_validate(source: str) -> dict:
    """Validate TOML syntax offline (requires Python 3.11+)."""
    try:
        import tomllib
        tomllib.loads(_check(source))
        return {"ok":True,"valid":True}
    except ImportError:
        return {"ok":False,"reason":"unsupported","error":"TOML requires Python 3.11+"}
    except (ValueError,RecursionError) as exc:
        return {**_fail(exc),"valid":False}

def text_unicode_summary(text: str) -> dict:
    """Count Unicode code points, categories and invisible format characters."""
    try:
        import unicodedata as u
        s = _check(text)
        if len(s) >= 256 and len(set(s[:128])) < 64:
            # Counts retain first-seen category order. For normal source/prose
            # look up each distinct character once, not once per occurrence.
            cats = collections.Counter()
            combining = 0
            # Bound temporary distinct-character storage even when the prefix
            # is ordinary prose and the suffix contains all unique symbols.
            for off in range(0, len(s), 4096):
                for c, count in collections.Counter(s[off:off+4096]).items():
                    cats[u.category(c)] += count
                    if u.combining(c):
                        combining += count
        else:
            cats = collections.Counter(map(u.category, s))
            combining = sum(bool(x) for x in map(u.combining, s))
        return {"ok":True,"characters":len(s),"bytes_utf8":len(s.encode("utf-8",errors="replace")),
                "categories":dict(cats),"format_characters":cats["Cf"],"combining":combining}
    except ValueError as exc:
        return _fail(exc)

def text_indentation_summary(text: str) -> dict:
    """Summarize leading tabs/spaces and mixed indentation."""
    try:
        rows=_check(text).splitlines(); hist=collections.Counter(); mixed=[]
        for n,line in enumerate(rows,1):
            if not line.strip(): continue
            if line[0] not in " \t":
                hist[(0, 0)] += 1
                continue
            prefix=line[:len(line)-len(line.lstrip(" \t"))]
            tabs=prefix.count("\t"); spaces=len(prefix)-tabs
            hist[(spaces,tabs)] += 1
            if spaces and tabs and len(mixed)<MAX_ITEMS:
                mixed.append(n)
        styles={f"spaces:{spaces},tabs:{tabs}":count for (spaces,tabs),count in hist.most_common(MAX_ITEMS)}
        return {"ok":True,"lines":len(rows),"styles":styles,"mixed_lines":mixed}
    except ValueError as exc:
        return _fail(exc)

def text_line_ending_summary(text: str) -> dict:
    """Count CRLF, LF and CR line terminators without modifying text."""
    try:
        s=_check(text); crlf=s.count("\r\n")
        return {"ok":True,"crlf":crlf,"lf":s.count("\n")-crlf,"cr":s.count("\r")-crlf,
                "final_newline":s.endswith(("\r","\n"))}
    except ValueError as exc:
        return _fail(exc)

def python_type_hint_coverage(source: str) -> dict:
    """Summarize annotated parameters and returns for Python functions."""
    try:
        nodes=[n for n in _statements(_tree(source)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
        args=[a for n in nodes for a in _arguments(n.args) if a.arg not in {"self","cls"}]
        return {"ok":True,"functions":len(nodes),"parameters":len(args),"annotated_parameters":sum(a.annotation is not None for a in args),
                "annotated_returns":sum(n.returns is not None for n in nodes)}
    except (SyntaxError,ValueError,RecursionError,MemoryError) as exc:
        return _fail(exc)

def python_exception_summary(source: str) -> dict:
    """List exception handlers by line and detect bare catches without executing code."""
    try:
        return _list([{"line":n.lineno,"bare":n.type is None,"named":isinstance(n.type,ast.Name)}
                      for n in _statements(_tree(source)) if isinstance(n,ast.ExceptHandler)])
    except (SyntaxError,ValueError,RecursionError,MemoryError) as exc:
        return _fail(exc)

def python_control_flow_inventory(source: str) -> dict:
    """Count loop/branch/return/raise/await nodes for a static Python overview."""
    try:
        kinds=(ast.For,ast.AsyncFor,ast.While,ast.If,ast.Return,ast.Raise,ast.Await,ast.Yield,ast.YieldFrom,ast.Try,ast.Match)
        counts=collections.Counter(type(n).__name__ for n in ast.walk(_tree(source)) if isinstance(n,kinds))
        return {"ok":True,"counts":dict(counts)}
    except (SyntaxError,ValueError,RecursionError,MemoryError) as exc:
        return _fail(exc)

def text_overlong_lines(text: str, width: int = 100) -> dict:
    """Report line numbers exceeding a configurable character count."""
    try:
        if type(width) is not int or not 20 <= width <= 500: raise ValueError("width")
        return _list([{"line":n,"length":len(line)} for n,line in enumerate(_check(text).splitlines(),1) if len(line)>width])
    except ValueError as exc:
        return _fail(exc)

def _reply_bounded(fn):
    """Enforce a byte cap even on huge identifiers or structured markup tag names."""
    @functools.wraps(fn)
    def checked(*args, **kwargs):
        result = fn(*args, **kwargs)
        size = len(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))
        if size > MAX_REPLY_BYTES:
            return {"ok": False, "reason": "output_limit", "error": "Report exceeds 16 KiB; select a smaller input."}
        return result
    return checked


TOOLS = (python_syntax,python_definitions,python_classes,python_imports,python_complexity,
         python_documentation_coverage,python_duplicate_imports,python_token_summary,
         markdown_heading_jumps,markdown_fence_summary,html_tag_inventory,html_accessibility_summary,
         xml_validate,xml_structure,toml_validate,text_unicode_summary,text_indentation_summary,
         text_line_ending_summary,python_type_hint_coverage,python_exception_summary,
         python_control_flow_inventory,text_overlong_lines)

# Preserve original names, annotations and signatures for MCP schema discovery.
TOOLS = tuple(_reply_bounded(fn) for fn in TOOLS)
for _tool in TOOLS:
    globals()[_tool.__name__] = _tool
