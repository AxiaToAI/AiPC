"""Cross-platform build: PyInstaller onefile + SHA256SUMS.txt.

Usage:  python tools/build_all.py
Output: dist/AiPC-<os>-<ver>[.exe] + dist/SHA256SUMS.txt

Windows keeps tools/build_exe.bat for local use (icon + version resource);
CI uses this script on all three OSes.
"""
from __future__ import annotations

import hashlib
import shutil
import zipfile
import os
import subprocess
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass  # раннеры Windows бывают с cp1252-консолью

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

# Data-only catalogs shipped in BOTH the worker and GUI. Never collect
# arbitrary JSON next to a developer checkout; keep inputs explicit.
STATIC_CATALOGS = ("tools.json", "client_registry.json")

def catalog_data_args():
    args = []
    for name in STATIC_CATALOGS:
        asset = ROOT / "aipc" / name
        if not asset.is_file():
            raise FileNotFoundError(f"Missing packaged public catalog: {name}")
        args += ["--add-data", f"{asset}:aipc"]
    return args

EXCLUDES = ["torch", "ultralytics", "cv2", "numpy", "matplotlib", "scipy", "pandas", "sklearn",
            "tensorflow", "IPython", "pytest", "_pytest", "notebook"]


def version() -> str:
    sys.path.insert(0, str(ROOT))
    from aipc import __version__

    return str(__version__)


def build() -> Path:
    ver = version()
    if sys.platform == "win32":
        name = f"AiPC_Win_{ver}"
    elif sys.platform == "darwin":
        name = f"AiPC_macOS_{ver}"
    else:
        name = f"AiPC_Linux_{ver}"
    cmd = [sys.executable, "-m", "PyInstaller", "--onefile",
           "--name", name, "--console", "--clean", "--noconfirm"]
    cmd += ["--collect-submodules", "aipc.locales", *catalog_data_args()]
    for mod in EXCLUDES:
        cmd += ["--exclude-module", mod]
    if sys.platform == "win32":
        ico = ROOT / "assets" / "AiPC.ico"
        if ico.exists():
            cmd += ["--icon", str(ico)]
    elif sys.platform == "darwin":
        icns = ROOT / "assets" / "AiPC.icns"
        if icns.exists():
            cmd += ["--icon", str(icns)]
        # Linux: у PyInstaller нет встраиваемых иконок для ELF —
        # иконка ставится через .desktop/hicolor при установке пакета.
    cmd.append(str(ROOT / "tools" / "exe_entry.py"))
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    out = DIST / (name + (".exe" if sys.platform == "win32" else ""))
    if not out.exists():
        # PyInstaller names mac dir differently — find it
        cands = sorted(DIST.glob(name + "*"))
        out = cands[0] if cands else out
    return out



def build_desktop() -> Path:
    """Portable onedir GUI and console worker; no extraction cost at startup."""
    ver = version()
    ico = ROOT / "assets" / "AiPC.ico"
    for name, runtime, entry, gui in (
        ("AiPC-Core", "core_runtime", "exe_entry.py", False),
        ("AiPC", "gui_runtime", "gui_entry.py", True),
    ):
        cmd = [sys.executable, "-m", "PyInstaller", "--onedir",
               "--windowed" if gui else "--console", "--name", name,
               "--contents-directory", runtime, "--clean", "--noconfirm",
               "--collect-submodules", "aipc.locales", *catalog_data_args()]
        if gui:
            for folder in ("art", "web_ui"):
                if (ROOT / "aipc" / folder).is_dir():
                    cmd += ["--add-data", f"{ROOT/'aipc'/folder}:aipc/{folder}"]
            cmd += ["--collect-all", "webview"]
        for mod in EXCLUDES:
            cmd += ["--exclude-module", mod]
        if ico.exists():
            cmd += ["--icon", str(ico)]
        cmd += ["--version-file", str(ROOT / "tools" / "version_info.txt"),
                str(ROOT / "tools" / entry)]
        subprocess.run(cmd, cwd=ROOT, check=True)
    desktop = DIST / "AiPC"
    companion = DIST / "AiPC-Core"
    shutil.copy2(companion / "AiPC-Core.exe", desktop / "AiPC-Core.exe")
    shutil.copytree(companion / "core_runtime", desktop / "core_runtime", dirs_exist_ok=True)
    package = DIST / f"AiPC_Win_{ver}_Desktop.zip"
    local_sums = desktop / "SHA256SUMS-Desktop.txt"
    files = sorted(p for p in desktop.rglob("*") if p.is_file() and p != local_sums)
    with local_sums.open("w", encoding="utf-8") as fh:
        for path in files:
            digestor = hashlib.sha256()
            with path.open("rb") as src:
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    digestor.update(block)
            digest = digestor.hexdigest()
            fh.write(f"{digest}  {path.relative_to(desktop).as_posix()}\n")
    # Do not publish a partially written or unverifiable ZIP. The previous
    # successful archive remains available if a new build is interrupted.
    from verify_desktop_package import verify_desktop_package
    pending = package.with_suffix(".zip.part")
    with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for path in (*files, local_sums):
            z.write(path, path.relative_to(desktop))
    result = verify_desktop_package(pending)
    os.replace(pending, package)
    print(f"Verified desktop ZIP: {result['files']} files, {result['bytes']} uncompressed bytes")
    return package


def sums(paths: list) -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    sums_file = DIST / "SHA256SUMS.txt"
    with sums_file.open("w", encoding="utf-8") as f:
        for p in paths:
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 256), b""):
                    h.update(chunk)
            f.write(f"{h.hexdigest()}  {Path(p).name}\n")
    print("wrote", sums_file)
    return sums_file


def main() -> int:
    DIST.mkdir(exist_ok=True)
    desktop_only = "--desktop-only" in sys.argv[1:]
    if desktop_only and sys.platform != "win32":
        raise SystemExit("--desktop-only requires Windows")
    targets = []
    if not desktop_only:
        out = build()
        print("built:", out, out.stat().st_size // 1048576, "MB")
        targets.append(out)
    if sys.platform == "win32":
        subprocess.run([sys.executable, str(ROOT / "tools" / "gen_version_info.py")], cwd=ROOT, check=True)
        targets.append(build_desktop())
    sums(targets)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
