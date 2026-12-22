"""Verify a Windows Desktop release ZIP without extracting or running anything."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

MANIFEST = 'SHA256SUMS-Desktop.txt'
REQUIRED = {'AiPC.exe', 'AiPC-Core.exe'}
MAX_MANIFEST = 8 * 1024 * 1024


def verify_desktop_package(path: Path) -> dict[str, int]:
    """Use the ZIP's manifest to verify the exact set and streaming content."""
    with zipfile.ZipFile(path, 'r') as archive:
        members = {}
        folded = set()
        for info in archive.infolist():
            name = info.filename.rstrip("/") if info.is_dir() else info.filename
            rel = PurePosixPath(name)
            # Windows extraction is case insensitive. Reject ambiguous paths,
            # absolute paths, ADS/drive syntax, dot segments, and links.
            if (not name or rel.is_absolute() or '\\' in name or ':' in name or
                    any(part in ('', '.', '..') or part.endswith((' ', '.')) for part in name.split('/')) or
                    stat.S_ISLNK(info.external_attr >> 16) or name.casefold() in folded):
                raise ValueError(f'Unsafe or duplicate ZIP path: {name!r}')
            folded.add(name.casefold())
            if info.is_dir():
                continue
            members[name] = info
        if not (REQUIRED | {MANIFEST}) <= members.keys():
            raise ValueError('Missing desktop executable, worker, or manifest')
        for prefix in ('gui_runtime/', 'core_runtime/'):
            if not any(n.startswith(prefix) for n in members):
                raise ValueError(f'Missing runtime: {prefix}')
        if members[MANIFEST].file_size > MAX_MANIFEST:
            raise ValueError('Manifest too large')
        expected = {}
        for line in archive.read(MANIFEST).decode('utf-8').splitlines():
            match = re.fullmatch(r'([0-9a-f]{64})  (.+)', line)
            if not match or match[2] == MANIFEST or match[2] in expected:
                raise ValueError('Invalid or duplicate manifest entry')
            expected[match[2]] = match[1]
        if set(expected) != set(members) - {MANIFEST}:
            raise ValueError('Manifest and ZIP file sets differ')
        size = 0
        for name, digest in expected.items():
            h = hashlib.sha256()
            with archive.open(members[name]) as f:
                for block in iter(lambda: f.read(1024 * 1024), b''):
                    h.update(block)
                    size += len(block)
            if h.hexdigest() != digest:
                raise ValueError(f'SHA256 mismatch: {name}')
        return {'files': len(expected), 'bytes': size}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_desktop_package(args.zip), indent=2))


if __name__ == '__main__':
    main()
