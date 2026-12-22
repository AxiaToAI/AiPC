@echo off
REM Build the CLI and the graphical desktop bundle. No installation or elevation.
chcp 65001 >nul
cd /d "%~dp0.."
python -m pip install -r requirements.txt || exit /b 1
python tools/build_icon.py || exit /b 1
python tools/gen_version_info.py || exit /b 1
python tools/build_all.py || exit /b 1
if /i "%~1"=="--setup" (
  python -m PyInstaller --onefile --name AiPC-Setup --console --uac-admin --icon assets\AiPC.ico --version-file tools\version_info.txt --collect-submodules aipc.locales --add-data "aipc\tools.json;aipc" tools/setup_entry.py || exit /b 1
  certutil -hashfile dist\AiPC-Setup.exe SHA256 > dist\SHA256SUMS-Setup.txt
)
echo Ready: dist\AiPC\AiPC.exe + companion and Desktop.zip
