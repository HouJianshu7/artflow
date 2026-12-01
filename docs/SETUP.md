# Setup and local operation

## Browser workspace

Use Python 3.10+ and install `requirements.txt` from the repository root. Install the official Codex CLI through its [official repository](https://github.com/openai/codex), then use its supported ChatGPT login flow. This application requires the non-interactive structured-output flags used in `providers.py`; incompatible CLI versions fail explicitly.

```powershell
python -m pip install -r requirements.txt
codex login
codex login status
python app.py
```

Visit http://127.0.0.1:8765. For Windows, `start.ps1` is also available. The application binds to loopback and is intended for one trusted local user, not an internet-facing server.

## Desktop companion

```powershell
python -m pip install -r requirements-desktop.txt
python desktop.py
```

Or launch `start-desktop.cmd`. Install packages into the same Python environment used by the launcher. Desktop mode adds PySide6; browser mode does not import it. Closing a component hides it; reopen it from the tray or component launcher. Use the tray's Quit action to exit the desktop host.

## Model configuration

The development default is `gpt-5.6-sol`. Availability depends on your account; choose a model your account supports:

```powershell
$env:ARTFLOW_CLOUD_MODEL="your-available-model"
python app.py
```

`ARTFLOW_CODEX_BINARY` can specify the absolute path to the official CLI executable. Authentication remains owned by that CLI. Do not commit account files or place credentials in source code. Model execution consumes your existing account allowance; no new paid search service is configured by this project. ChatGPT login does not establish a particular institutional/Edu entitlement.

The optional local adapter uses `ARTFLOW_PROVIDER=ollama`; it is a manually selected alternative, not automatic hybrid routing. Its capabilities and output quality depend on the configured local model. The documented real-model demonstration used the ChatGPT-authenticated provider.

## Reference browsing

Public-source searches prioritize Pinterest and Pixiv. Results, original pages and previews may be unavailable, incomplete or blocked. Manual import is a fallback. Some optional browser-assisted flows require:

```powershell
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
```

An image preview is separate from source-text verification. Use **Image references → Research and verify reference sources** when you need original-page quotations. The recorded chat did not hand off that request to the research form. Always review source meaning and image usage rights.

## Separate projects, data and backup

```powershell
python app.py --port 8766 --data-dir ./demo-data
python desktop.py --port 8767 --data-dir ./demo-data
```

The default `data/` directory stores SQLite state and associated files. Stop the application before backing up the entire directory; copying only the database omits attachments and packages. Local data are unencrypted. Window layout is stored with the selected data directory. Never commit `data/`, browser sessions or account files.

## Frontend checks

The built browser bundle is included. After editing its source, run:

```powershell
python scripts/build_ui.py
```

Optional DOM checks require Node.js and jsdom:

```powershell
npm install --prefix build/i18n-check --no-audit --no-fund jsdom
node tests/test_ui_i18n.cjs
node tests/test_widget_ui.cjs
node tests/test_reference_widget_ui.cjs
```

The Python regression suite uses isolated data and mocked model responses; it does not require your model credentials:

```powershell
python -m unittest discover -s tests -v
```

Synthetic image fixtures are under `demo-fixtures/`. The file named `fake-credentials.txt` is an explicitly fictional test sentinel, not a real credential.
