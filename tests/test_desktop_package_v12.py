"""Release verification tests: a ZIP is never extracted or executed."""
import hashlib
import zipfile

import pytest
from tools.verify_desktop_package import verify_desktop_package


def _build(path, *, extra_name=None, omit=None, mismatch=False, omit_runtime=False):
    entries = {'AiPC.exe': b'gui', 'AiPC-Core.exe': b'core',
               'gui_runtime/a': b'webview', 'core_runtime/b': b'python'}
    if omit_runtime:
        del entries['gui_runtime/a']
    if extra_name:
        entries[extra_name] = b'other'
    manifest = ''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name, data in entries.items() if name != omit)
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in entries.items():
            archive.writestr(name, data + (b'bad' if mismatch and name == 'AiPC.exe' else b''))
        archive.writestr('SHA256SUMS-Desktop.txt', manifest)
    return path


def test_exact_manifest(tmp_path):
    assert verify_desktop_package(_build(tmp_path/'package.zip')) == {'files': 4, 'bytes': 20}


@pytest.mark.parametrize('bad', ['../foo', '/root', 'core_runtime/../foo', 'AiPC.EXE', 'gui_runtime/a:stream', 'foo.'])
def test_bad_zip_path(tmp_path, bad):
    with pytest.raises(ValueError, match='Unsafe or duplicate'):
        verify_desktop_package(_build(tmp_path/'package.zip', extra_name=bad))


@pytest.mark.parametrize('kwargs', [{'omit': 'AiPC-Core.exe'}, {'mismatch': True}, {'omit_runtime': True}])
def test_corruption_or_incomplete_pack(tmp_path, kwargs):
    with pytest.raises(ValueError):
        verify_desktop_package(_build(tmp_path/'package.zip', **kwargs))
