"""Desk snapshots and input tests: these do not run the actions in the menu."""
import io
import os
import sys

import pytest
from rich.cells import cell_len
from rich.console import Console

from aipc import menu, tui_v12 as ui
from aipc.menu import MenuItem, MenuState


def state(**changes):
    values = dict(title='menu', items=[MenuItem('Launch AiPC-Core', 'run', 'background server, IDE-style handshake'),
                  MenuItem('Stop', 'stop', 'only our own process'),
                  MenuItem('Diagnostics', 'doctor', 'install, PATH, IDE configs'),
                  MenuItem('Exit', 'exit', 'close the menu')], groups=None, selected=0, mode='ask',
                  lang='en', theme='green', core_running=False, version='1.2.0', no_color=True,
                  ascii=True, tools=150, show_title=False)
    values.update(changes)
    return MenuState(**values)


def shot(s, desk=None, width=80, height=24, color=False):
    output = io.StringIO()
    console = Console(file=output, width=width, height=height, force_terminal=color,
                      color_system='truecolor' if color else None, no_color=False, highlight=False, legacy_windows=False)
    console.print(ui.render(s, desk or ui.Desk(), width, height))
    return output.getvalue()


def keys(s, desk, *chars):
    out = None
    for ch in chars:
        out = ui.handle(s, desk, 'char:'+ch if len(ch) == 1 else ch)
    return out


def test_wide_snapshot():
    output = shot(state(), width=96)
    assert output.splitlines()[0] == '/// AiPC  by SYSIK'+' '*72+'v1.2.0'
    assert 'o Core stopped  |  mode ask  |  150 tools  |  EN' in output
    assert 'ACTIONS' in output and '01/04' in output
    assert ' |  Launch AiPC-Core' in output and ' |  background server, IDE-style handshake' in output
    assert ' > 1  Launch AiPC-Core' in output and '/ Search   ? Help' in output
    assert output.isascii() and '\x1b' not in output


@pytest.mark.parametrize('width,height', [(16,5), (24,9), (34,18), (60,16), (90,24), (148,30)])
@pytest.mark.parametrize('page', ['actions', 'help', 'search', 'languages'])
def test_fit_and_focus(width,height,page):
    s = state(items=[MenuItem('幾何学的な要素'+str(i),f'item{i}','診断の結果'*12) for i in range(40)])
    desk = ui.Desk(page=page, cursor=37)
    output = shot(s, desk, width=width, height=height)
    assert max(map(cell_len, output.splitlines())) <= width
    assert len(output.splitlines()) <= height
    if page in ('actions','search'):
        assert '> 38' in output
    assert '\x1b' not in output


def test_names_are_literal_not_ansi_or_markup():
    s = state(items=[MenuItem('[red]safe[/red]\x1b[2J\u202e', 'x')], theme='amber')
    output = shot(s, width=95)
    assert '[red]safe[/red]' in output and '\x1b' not in output and '\u202e' not in output


def test_themes_and_no_color():
    color = shot(state(ascii=False, no_color=False, theme='amber'), width=96, color=True)
    assert '\x1b[' in color and '255;176;0' in color and '❯' in color
    assert '38;2;' not in shot(state(no_color=True), color=True)


def test_search_keeps_original_index_and_ignores_empty_result():
    s, desk = state(), ui.Desk()
    keys(s,desk, '/', *'pAth')
    assert [r.value for r in ui.entries(s,desk)] == [2]
    assert keys(s,desk,'enter') == ('select',2)
    keys(s,desk,'z')
    assert keys(s,desk,'enter') == ('noop',None)
    assert 'No matches' in shot(s,desk)
    keys(s,desk,'backspace','esc')
    assert (desk.page, desk.cursor) == ('actions', 0)


def test_search_intercepts_quit_digits_letters_and_bounds_query():
    s, desk = state(), ui.Desk()
    keys(s,desk,'/',*'qwls17?')
    assert desk.query == 'qwls17?' and desk.page == 'search'
    keys(s,desk,*('z'*100))
    assert len(desk.query) == 64


def test_native_name_search_and_escape_returns_to_selection(monkeypatch):
    monkeypatch.setattr(ui,'locales',lambda: (('en','English'),('fr','Français'),('ru','Русский')))
    s, desk = state(lang='ru'), ui.Desk(cursor=2)
    keys(s,desk,'д')
    assert (desk.page,desk.cursor) == ('languages',2)
    keys(s,desk,*'francais')
    assert keys(s,desk,'enter') == ('language','fr')
    keys(s,desk,'esc')
    assert (desk.page,desk.cursor) == ('actions',2)
    desk.language_only=True
    ui.open_languages(s,desk)
    assert keys(s,desk,'esc') == ('quit',None)


def test_all_navigation_and_help_do_not_execute():
    s,d = state(),ui.Desk()
    for key in ('w','ы','down','up','end','home','tab'):
        assert keys(s,d,key) == ('refresh',None)
    keys(s,d,'?')
    assert 'Keyboard' in shot(s,d).title() and 'Ctrl+C' in shot(s,d)
    assert keys(s,d,'enter') == ('refresh',None) and d.page=='actions'
    assert keys(s,d,'0') == ('select',3)
    assert keys(s,d,'9') == ('noop',None)
    assert keys(s,d,'й') == ('quit',None)


@pytest.mark.skipif(os.name == 'nt', reason='POSIX pipe')
@pytest.mark.parametrize('raw,key',[(b'\x1b','esc'),(b'\x1b[A','up'),(b'\x1b[4~','end'),
                                       ('ц'.encode(),'char:ц'),(b'\x03','interrupt'),(b'\r','enter')])
def test_posix_input_sequences(raw,key):
    r,w=os.pipe()
    try:
        os.write(w,raw)
        assert menu._desk_posix_key(r)==key
    finally:
        os.close(r); os.close(w)


def test_numeric_fallback_never_dispatches_on_bad_input(monkeypatch):
    monkeypatch.setattr('builtins.input',lambda *_: '??')
    assert menu._fallback_numeric_menu('menu',state().items)=='quit'


def test_switch_language_preserves_item_and_config(monkeypatch):
    import aipc.config as C
    from aipc.i18n import t
    monkeypatch.setattr(C,'load_config',lambda:{'language':'en','lang':'ru','mode':'read-only'})
    saved=[]
    monkeypatch.setattr(C,'save_config',lambda c:saved.append(c))
    s=state()
    menu._switch_desk_language(s,'ru')
    assert s.items[0].key=='run' and s.items[0].label==t('menu.run',lang='ru')
    assert saved==[{'language':'ru','mode':'read-only'}]


def test_standalone_picker_cancels_and_does_not_save(monkeypatch):
    monkeypatch.setattr(sys.stdin,'isatty',lambda:False)
    monkeypatch.setattr('builtins.input',lambda *_: 'missing')
    assert menu.pick_language() is None
    monkeypatch.setattr('builtins.input',lambda *_: 'en')
    assert menu.pick_language()=='en'


def test_catalog_search_and_details_never_dispatch_tools(tmp_path):
    manifest=tmp_path/'tools.json'
    manifest.write_text('{"tools":[{"name":"zoom_in","args":["scale"]},{"name":"read_text","args":["path","max_chars"]}]}')
    s,d=state(),ui.Desk(cursor=2)
    assert keys(s,d,'t')==('load_catalog',None)
    d.catalog=ui.read_catalog(manifest)
    assert [r.key for r in d.catalog]==['read_text','zoom_in']
    keys(s,d,*'max_chars')
    assert keys(s,d,'enter')==('refresh',None) and d.page=='detail'
    output=shot(s,d,width=45)
    assert 'Arguments:' in output and 'path, max_chars' in output
    assert keys(s,d,'enter')==('refresh',None) and d.page=='catalog'
    assert d.query=='max_chars' and keys(s,d,'esc')==('refresh',None)
    assert d.page=='actions' and d.cursor==2


@pytest.mark.skipif(os.name == 'nt', reason='POSIX pseudo-terminal')
@pytest.mark.parametrize('keystrokes', [b'/Diagnostics\r', 'lru\r/диагно\r'.encode()])
def test_real_tty_filter_enter_runs_no_action(tmp_path,keystrokes):
    """Mint a private PTY; drive the actual Live loop, not the user's console."""
    import pty
    import select
    import subprocess
    import time
    master,slave=pty.openpty()
    child=None
    try:
        program=("from aipc.menu import MenuItem,run_menu;"
                 "print('RESULT=',run_menu('Demo',[MenuItem('First','one'),MenuItem('Diagnostics','doctor')]),flush=True)")
        child=subprocess.Popen([sys.executable,'-c',program],stdin=slave,stdout=slave,stderr=slave,
                               env={**os.environ,'TERM':'xterm-256color','NO_COLOR':'1','AIPC_ASCII':'1'},close_fds=True)
        os.close(slave); slave=-1
        data=b''; sent=False; until=time.monotonic()+7
        while time.monotonic()<until:
            if not select.select([master],[],[],0.1)[0]:
                continue
            try:
                got=os.read(master,65536)
            except OSError:
                break
            if not got:
                break
            data+=got
            if not sent and b'First' in data:
                os.write(master,keystrokes); sent=True
            if b'RESULT= 1' in data:
                break
        assert sent and b'RESULT= 1' in data, data[-700:]
        assert data.count(b'\x1b[?1049h')==1 and data.count(b'\x1b[?1049l')==1
        assert child.wait(timeout=2)==0
    finally:
        if child is not None and child.poll() is None:
            child.terminate(); child.wait(timeout=2)
        os.close(master)
        if slave != -1:
            os.close(slave)


@pytest.mark.parametrize('chars,want', [(['\x00','H'],'up'),(['\xe0','G'],'home'),
                                      (['\xe0','O'],'end'),(['\r'],'enter'),(['?'],'char:?'),
                                      (['д'],'char:д'),(['\x08'],'backspace')])
def test_windows_input_decodes_modal_keys(monkeypatch,chars,want):
    from types import SimpleNamespace
    source=iter(chars)
    monkeypatch.setitem(sys.modules,'msvcrt',SimpleNamespace(getwch=lambda:next(source)))
    assert menu._desk_windows_key()==want
