@echo off
cd /d "%~dp0"
set "PYTHONPATH=%~dp0build\python-deps;%PYTHONPATH%"
python -c "import PySide6.QtWebEngineWidgets; import pathlib,subprocess,sys; p=pathlib.Path(sys.executable).with_name('pythonw.exe'); subprocess.Popen([str(p) if p.exists() else sys.executable,'desktop.py',*sys.argv[1:]],creationflags=0x08000000)" %*
if errorlevel 1 (
  echo Install dependencies: python -m pip install -r requirements.txt -r requirements-desktop.txt
  pause
)
