"""Build a native target on its actual runner and smoke-test the frozen MCP server."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import platform
import subprocess
import sys
import struct
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def native_target() -> str:
    os_name = {"win32": "windows", "darwin": "macos", "linux": "linux"}.get(sys.platform)
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(
        platform.machine().lower()
    )
    if not os_name or not arch:
        raise RuntimeError(f"Unknown native architecture: {sys.platform}/{platform.machine()}")
    return f"{os_name}-{arch}"


async def smoke_core(binary: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="aipc-release-smoke-") as directory:
        env = {**os.environ, "AIPC_HOME": directory, "HOME": directory,
               "USERPROFILE": directory, "APPDATA": directory, "LOCALAPPDATA": directory,
               "PYTHONUTF8": "1"}
        for profile, expected in (("minimal", 12), ("full", 151)):
            params = StdioServerParameters(command=str(binary), args=["mcp", "--profile", profile],
                                           cwd=directory, env=env)
            async with asyncio.timeout(90):
                with open(os.devnull, "w") as err:
                    async with stdio_client(params, errlog=err) as streams:
                        async with ClientSession(*streams) as session:
                            await session.initialize()
                            names = {t.name for t in (await session.list_tools()).tools}
                            assert len(names) == expected and "aipc_status" in names, (profile, len(names))
                            status = await session.call_tool("aipc_status", {})
                            assert not status.isError, (profile, status)
                            print(f"Frozen {profile}: {len(names)} tools, status OK", flush=True)


def verify_architecture(binary: Path, target: str) -> None:
    with binary.open("rb") as f:
        magic = f.read(4)
        is_arm = target.endswith("arm64")
        if target.startswith("windows-"):
            assert magic[:2] == b"MZ", binary
            f.seek(0x3c)
            offset = struct.unpack("<I", f.read(4))[0]
            f.seek(offset)
            assert f.read(4) == b"PE\0\0", binary
            assert struct.unpack("<H", f.read(2))[0] == (0xAA64 if is_arm else 0x8664), binary
        elif target.startswith("linux-"):
            assert magic == b"\x7fELF", binary
            assert f.read(2) == b"\x02\x01", "Expected little-endian ELF64"
            f.seek(18)
            assert struct.unpack("<H", f.read(2))[0] == (183 if is_arm else 62), binary
        else:
            assert magic == b"\xcf\xfa\xed\xfe", "Expected native thin Mach-O 64"
            assert struct.unpack("<I", f.read(4))[0] == (0x100000C if is_arm else 0x1000007), binary
    print(f"Architecture verified: {binary.name}: {target}")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, choices=["windows-x64", "windows-arm64", "macos-arm64", "macos-x64",
                                                           "linux-x64", "linux-arm64"])
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    assert native_target() == args.target, (native_target(), args.target)
    sys.path.insert(0, str(ROOT))
    from aipc import __version__
    assert os.environ["AIPC_RELEASE_TAG"] == f"v{__version__}", "Tag/version mismatch"
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_all.py")], cwd=ROOT, check=True)
    if args.target.startswith("windows-"):
        binary = DIST / f"AiPC_Win_{__version__}.exe"
        desktop = DIST / f"AiPC_Win_{__version__}_Desktop.zip"
        if args.target == "windows-arm64":
            renamed_binary = DIST / f"AiPC_Win_{__version__}_arm64.exe"
            renamed_desktop = DIST / f"AiPC_Win_{__version__}_arm64_Desktop.zip"
            binary.rename(renamed_binary)
            desktop.rename(renamed_desktop)
            binary, desktop = renamed_binary, renamed_desktop
        files = [binary, desktop]
        for name in ("AiPC.exe", "AiPC-Core.exe"):
            verify_architecture(DIST / "AiPC" / name, args.target)
        asyncio.run(smoke_core(DIST / "AiPC" / "AiPC-Core.exe"))
    else:
        prefix = "AiPC_macOS" if sys.platform == "darwin" else "AiPC_Linux"
        binary = DIST / f"{prefix}_{__version__}"
        suffix = {"macos-x64": "_x64", "linux-arm64": "_arm64"}.get(args.target, "")
        if suffix:
            renamed = binary.with_name(binary.name + suffix)
            binary.rename(renamed)
            binary = renamed
        files = [binary]
    assert all(f.is_file() and f.stat().st_size > 0 for f in files)
    verify_architecture(binary, args.target)
    version = subprocess.run([str(binary), "--version"], check=True, capture_output=True, text=True, timeout=90)
    assert version.stdout.strip() == __version__, version.stdout
    asyncio.run(smoke_core(binary))
    lines = "".join(f"{sha(f)}  {f.name}\n" for f in files)
    (DIST / f"SHA256SUMS-{args.manifest}.txt").write_text(lines, encoding="utf-8", newline="\n")
    print(f"Native {args.target}: checked {len(files)} release artifact(s)")


if __name__ == "__main__":
    main()
