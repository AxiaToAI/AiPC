"""AiPC desk: a keyboard-only, event-driven terminal workspace.

The session reducer and the renderer do not read config, invoke actions or touch the
screen they describe. Menu choices always map to the caller's original index.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
import json
import unicodedata

from rich.cells import cell_len
from rich.console import Group
from rich.text import Text

from . import i18n

if TYPE_CHECKING:
    from .menu import MenuState


@dataclass
class Desk:
    page: str = 'actions'   # actions | search | languages | help | catalog | detail
    cursor: int = 0         # relative to the filtered result set, not action id
    query: str = ''
    language_only: bool = False
    home_cursor: int = 0
    catalog: tuple[Entry, ...] = ()
    detail: Entry | None = None


@dataclass(frozen=True)
class Entry:
    value: int | str
    key: str
    label: str
    detail: str = ''
    summary: str = ''


def clean(value: str) -> str:
    """Plain one-line content; do not emit terminal or bidi control sequences."""
    return ''.join(' ' if c in '\n\r\t' else c for c in value
                   if c in '\n\r\t' or unicodedata.category(c) not in {'Cc', 'Cs'}
                   and c not in '\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069')


def _fold(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                   if not unicodedata.combining(c))


def locales() -> tuple[tuple[str, str], ...]:
    return i18n.available_languages()


def read_catalog(path: Path | None = None) -> tuple[Entry, ...]:
    """Load only the static release's display manifest, never import an MCP server."""
    if path is None:
        pkg = Path(__file__).resolve().parent
        path = next((p for p in (pkg/'tools.json', pkg.parent/'tools.json') if p.is_file()), None)
    if path is None:
        return ()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ()
    if not isinstance(data, dict) or not isinstance(data.get('tools'), list):
        return ()
    rows = []
    for tool in data['tools']:
        if not isinstance(tool, dict) or not isinstance(tool.get('name'), str):
            continue
        name = clean(tool['name']).strip()
        if not name:
            continue
        args = tool.get('args', [])
        args = [clean(a) for a in args if isinstance(a, str)] if isinstance(args, list) else []
        desc = tool.get('description', '')
        rows.append(Entry(name, name, name, ', '.join(args), clean(desc) if isinstance(desc, str) else ''))
    return tuple(sorted(rows, key=lambda row: row.key))


def entries(state: MenuState, desk: Desk) -> list[Entry]:
    if desk.page == 'languages':
        rows = [Entry(code, code, name, code) for code, name in locales()]
    elif desk.page in ('catalog', 'detail'):
        rows = list(desk.catalog)
    else:
        rows = [Entry(idx, item.key, item.label, item.hint) for idx, item in enumerate(state.items)]
    terms = _fold(desk.query.strip()).split()
    if not terms:
        return rows
    result = []
    for r in rows:
        haystack = _fold(' '.join((r.key, r.label, r.detail, r.summary)))
        if all(q in haystack for q in terms):
            result.append(r)
    return result


def open_languages(state: MenuState, desk: Desk) -> None:
    desk.home_cursor = desk.cursor
    desk.page, desk.query = 'languages', ''
    desk.cursor = next((i for i, pair in enumerate(locales()) if pair[0] == state.lang), 0)


def _back(desk: Desk):
    if desk.language_only:
        return ('quit', None)
    desk.page, desk.query, desk.cursor = 'actions', '', desk.home_cursor
    return ('refresh', None)


def handle(state: MenuState, desk: Desk, key: str) -> tuple[str, int | str | None]:
    """Reduce a normalized key or 'char:X'. Only an explicit choice dispatches."""
    if key == 'interrupt':
        return ('quit', None)
    if desk.page == 'detail':
        if key in {'esc', 'enter', 'backspace'}:
            desk.page, desk.detail = 'catalog', None
            return ('refresh', None)
        return ('noop', None)
    if desk.page == 'help':
        return _back(desk) if key in {'esc', 'enter', 'char:?', 'char:q', 'char:Q'} else ('noop', None)
    editing = desk.page in {'search', 'languages', 'catalog'}
    if editing and (key.startswith('char:') or key == 'backspace'):
        query = desk.query[:-1] if key == 'backspace' else (desk.query + clean(key[5:]))[:64]
        if query == desk.query:
            return ('noop', None)
        desk.query, desk.cursor = query, 0
        return ('refresh', None)
    if not editing and key.startswith('char:'):
        ch = key[5:].lower()
        if ch in ('w', 'ц', 'k'):
            key = 'up'
        elif ch in ('s', 'ы', 'j'):
            key = 'down'
        elif ch in ('q', 'й'):
            return ('quit', None)
        elif ch in ('l', 'д'):
            open_languages(state, desk)
            return ('refresh', None)
        elif ch in ('t', 'е'):
            desk.home_cursor = desk.cursor
            desk.page, desk.cursor, desk.query = 'catalog', 0, ''
            return ('load_catalog', None)
        elif ch in ('/', '?'):
            desk.home_cursor = desk.cursor
            desk.page, desk.cursor, desk.query = ('search' if ch == '/' else 'help'), 0, ''
            return ('refresh', None)
        elif ch in '0123456789' and len(ch) == 1:
            from .menu import display_numbers
            nums = display_numbers(state.items)
            return ('select', nums.index(ch)) if ch in nums else ('noop', None)
    if key == 'esc':
        return _back(desk) if editing else ('quit', None)
    rows = entries(state, desk)
    if not rows:
        return ('noop', None)
    old = max(0, min(len(rows)-1, desk.cursor))
    if key == 'enter':
        if desk.page == 'catalog':
            desk.detail, desk.page = rows[old], 'detail'
            return ('refresh', None)
        return ('language' if desk.page == 'languages' else 'select', rows[old].value)
    new = {'up': (old-1) % len(rows), 'down': (old+1) % len(rows),
           'home': 0, 'end': len(rows)-1, 'tab': (old+1) % len(rows)}.get(key, old)
    if new == old:
        return ('noop', None)
    desk.cursor = new
    return ('refresh', None)


_LABELS = {'tui.search': 'Search', 'tui.no_matches': 'No matches', 'tui.help': 'Help',
           'tui.actions': 'Actions', 'tui.back': 'Back', 'tui.core': 'Core',
           'tui.shortcuts': 'Keyboard shortcuts', 'tui.catalog': 'Tool catalog', 'tui.arguments': 'Arguments'}


def render(state: MenuState, desk: Desk, width: int, height: int = 24) -> Group:
    from .menu import THEMES, _ascii_clean, _tools_word, display_numbers

    width, height = max(1, min(132, width)), max(1, height)
    am = state.ascii
    pal = THEMES.get(state.theme, THEMES['green'])
    accent = 'bold' if state.no_color else 'bold ' + pal['accent']
    muted = '' if state.no_color else pal['muted']
    stroke = '' if state.no_color else pal['border']
    bright = 'bold' if state.no_color else 'bold ' + pal['white']
    danger = 'bold' if state.no_color else 'bold #ff6b6b'
    rule, bar = ('-', '|') if am else ('─', '│')
    mark = '>' if am else '❯'
    sep = '  |  ' if am else '  ·  '
    lang = state.lang

    def tr(key):
        return i18n.t(key, _LABELS.get(key, ''), lang=lang)

    def line(*chunks, limit=None):
        out = Text(no_wrap=True, overflow='crop')
        for string, style in chunks:
            value = clean(str(string))
            out.append(_ascii_clean(value) if am else value, style=style or None)
        out.truncate(width if limit is None else limit, overflow='crop')
        return out

    def columns(left, right, split, right_style=''):
        left.truncate(split, overflow='crop')
        left.append(' ' * max(0, split - left.cell_len))
        left.append(bar + '  ', style=stroke or None)
        left.append_text(right if isinstance(right, Text) else line((right, right_style)))
        left.truncate(width, overflow='crop')
        return left

    header = line(('/// ', accent), ('AiPC', bright), ('  by SYSIK', muted))
    ver = 'v' + str(state.version)
    if header.cell_len + len(ver) + 2 <= width:
        header.append(' ' * (width - len(ver) - header.cell_len) + ver, style=muted or None)
    top = [header]
    if height >= 8:
        count = _tools_word(state.tools, lang)
        led = ('*' if am else '●') if state.core_running else ('o' if am else '○')
        top.append(line((led + ' ', accent if state.core_running else muted),
                        (tr('tui.core') + ' ' + tr('core.running' if state.core_running else 'core.stopped'), ''),
                        (sep, stroke), (tr('hdr.mode') + ' ' + state.mode, bright),
                        (sep, stroke), (count, ''), (sep, stroke), (lang.upper(), muted)))
    if height >= 14 and state.notice:
        top.append(line((state.notice, accent)))
    if height >= 18:
        top.append(Text(''))
    rows = entries(state, desk)
    cursor = min(max(desk.cursor, 0), max(0, len(rows)-1))
    titles = {'languages': 'title.lang', 'search': 'tui.search', 'help': 'tui.shortcuts', 'catalog': 'tui.catalog', 'detail': 'tui.catalog'}
    title = tr(titles[desk.page]) if desk.page in titles else (state.title if state.show_title else tr('tui.actions'))
    number = '' if desk.page == 'help' else f'{cursor+1 if rows else 0:02d}/{len(rows):02d}'
    label = line((title.upper() + '  ', bright))
    label.truncate(max(0, width - len(number) - 2), overflow='crop')
    label.append(rule * max(0, width - label.cell_len - len(number) - 1), style=stroke or None)
    if number:
        label.append(' ' + number, style=muted or None)
    top.append(label)
    if desk.page in ('search', 'languages', 'catalog'):
        top.append(line(('/ ', accent), (desk.query or tr('tui.search'), bright if desk.query else muted), ('_', accent)))

    nav = 'Up/Dn' if am else '↑↓'
    if desk.page in ('search', 'languages', 'catalog'):
        hints = [(nav, tr('footer.do')), ('Enter', tr('footer.open')), ('Esc', tr('tui.back'))]
    elif desk.page in ('help', 'detail'):
        hints = [('Esc', tr('tui.back'))]
    else:
        hints = [('/', tr('tui.search')), ('?', tr('tui.help')), ('T', tr('tui.catalog')), ('L', tr('title.lang')),
                 ('Enter', tr('footer.open')), ('Q', tr('footer.exit'))]
    foot = Text(no_wrap=True, overflow='crop')
    for key, desc in hints:
        part = line((key, accent), (' ' + desc, muted))
        if foot and foot.cell_len + part.cell_len + 3 > width:
            break
        if foot:
            foot.append('   ')
        foot.append_text(part)
    # On a very short terminal the selected row / focused control takes priority.
    if len(top) + 2 > height:
        top = top[-1:] if height >= 3 else []
    budget = max(1, height - len(top) - (1 if height > 1 else 0))
    body = []
    if desk.page == 'detail' and desk.detail:
        value = desk.detail
        detail = (_wrap(value.label, width) + _wrap(value.summary, width) +
                  [tr('tui.arguments')+':'] + _wrap(value.detail or '()', width))
        body.extend(line((text, bright if i == 0 else muted)) for i, text in enumerate(detail[:budget]))
    elif desk.page == 'help':
        keys = [(nav+' / W S / J K', tr('footer.do')), ('Home / End', tr('footer.nav')),
                ('Enter / 1-9 / 0', tr('footer.open')), ('/', tr('tui.search')),
                ('L', tr('title.lang')), ('T', tr('tui.catalog')), ('? / Esc', tr('tui.back')), ('Q / Ctrl+C', tr('footer.exit'))]
        body.extend(line((k.ljust(20), accent), (d, '')) for k, d in keys[:budget])
    elif not rows:
        body.append(line((tr('tui.no_matches'), muted)))
    else:
        wide = width >= 92 and height >= 12 and desk.page != 'languages'
        split = min(50, width // 2)
        start = min(max(0, cursor - budget//2), max(0, len(rows)-budget))
        nums = display_numbers(state.items)
        side = []
        if wide:
            chosen = rows[cursor]
            side.append(line((chosen.label, bright), limit=width-split-3))
            if desk.page == 'catalog':
                side.extend(line((seg, muted)) for seg in _wrap(chosen.summary, width-split-3))
                side.append(line((tr('tui.arguments'), accent)))
            for seg in _wrap(chosen.detail or ('()' if desk.page == 'catalog' else ''), width-split-3):
                side.append(line((seg, muted)))
            if desk.page != 'catalog':
                side.extend([Text(''), line(('Enter', accent), ('  '+tr('footer.open'), muted))])
        bands = set()
        if desk.page == 'actions' and state.groups and start == 0:
            # Keep compact view scrollable, retaining section breaks when all rows fit.
            band_starts = {g[0] for g in state.groups[1:] if g}
            if len(rows)+len(band_starts) <= budget:
                bands = band_starts
        for pos, entry in enumerate(rows[start:start+budget], start):
            if entry.key in bands:
                i = len(body)
                spacer = line(('   '+rule*3, stroke))
                body.append(columns(spacer, side[i] if i < len(side) else '', split) if wide else spacer)
            focus = pos == cursor
            style = (danger if entry.key in {'stop', 'kill', 'exit'} and desk.page != 'languages' else accent) if focus else muted
            lead = (' ' + mark + ' ') if focus else '   '
            code = (entry.key if desk.page == 'languages' else f'{pos+1:02d}' if desk.page == 'catalog'
                    else nums[int(entry.value)])
            row = line((lead, style), (code.ljust(6 if desk.page == 'languages' else 3), style),
                       (entry.label, bright if focus else ''))
            if wide:
                i = len(body)
                row = columns(row, side[i] if i < len(side) else '', split)
            body.append(row)
        if not wide and desk.page != 'languages' and len(body)+2 <= budget and rows[cursor].detail:
            body.append(Text(''))
            body.extend(line((s, muted)) for s in _wrap(rows[cursor].detail, width)[:budget-len(body)])
    if len(top)+len(body)+len([foot])+1 <= height:
        body.append(Text(''))
    return Group(*(top+body+([foot] if height>1 else []))[:height])


def _wrap(text: str, width: int) -> list[str]:
    """Wrap whole words when possible, splitting long unspaced CJK runs by cell."""
    lines, row = [], ''
    for word in clean(text).split():
        if row and cell_len(row+' '+word) > width:
            lines.append(row)
            row = ''
        if row:
            row += ' '
        for char in word:
            if row and cell_len(row)+cell_len(char) > width:
                lines.append(row)
                row = ''
            row += char
    if row:
        lines.append(row)
    return lines
