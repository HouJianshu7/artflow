<h1 align="center">ArtFlow</h1>
<p align="center"><strong>A creative-workflow companion for digital artists.</strong><br>Remember the next step. Keep references nearby. Deliver with confidence.</p>
<p align="center">Windows desktop · Local storage · English / 中文 · Explicit approval</p>
<p align="center"><a href="README.zh-CN.md">中文介绍</a> · <a href="#quick-start">Quick start</a> · <a href="https://github.com/HouJianshu7/artflow/releases/tag/v0.1.0">Watch the demo</a> · <a href="docs/ARCHITECTURE.md">Architecture</a></p>

[![Actual ArtFlow browser workflow: notes, source research and approved delivery](docs/media/workflow.gif)](https://github.com/HouJianshu7/artflow/releases/download/v0.1.0/ArtFlow_Demo.mp4)

*Actual browser-mode workflow using synthetic test files. The full narrated demonstration is 7:41. Desktop component captures are shown below.*

## Made for the work around drawing

I built ArtFlow around a problem in my own digital drawing practice: I forget small decisions and unfinished tasks between sessions. References, exported versions and submission requirements also end up scattered across windows and folders.

ArtFlow brings that context together in a conversational assistant, with separate companion windows for notes, versions and references. Artistic decisions stay with the artist; the assistant does not interpret, judge or modify the artwork.

## Four companion windows

<table>
<tr><th>Assistant</th><th>Creative notes</th><th>Versions</th><th>Image references</th></tr>
<tr>
<td><img src="docs/media/chat.png" alt="Assistant component showing a chat attachment" width="220"></td>
<td><img src="docs/media/notes.png" alt="Notes component with a saved idea and unfinished signature check" width="220"></td>
<td><img src="docs/media/versions.png" alt="Versions component displaying a PNG export and confirmed dimensions" width="220"></td>
<td><img src="docs/media/references.png" alt="References component with a saved Pinterest preview and source link" width="220"></td>
</tr>
<tr><td>Talk through the next step.</td><td>Keep decisions and to-dos visible.</td><td>Check the current export.</td><td>Browse references beside your work.</td></tr>
</table>

Move, resize, pin, fold or hide the windows independently. They share the current project, language and backend, and remember layout preferences. The browser workspace remains available as a full-page alternative. These are actual offscreen Qt captures with test data; [capture provenance](docs/media/ATTRIBUTION.md) and [verification limits](docs/VERIFICATION.md) are documented.

## What you can do

| Capability | How it helps |
|---|---|
| **Remember across sessions** | Turn one message into multiple categorized notes, keep to-dos, and recover project context after restarting. |
| **Plan the next session** | Save a short executable plan, run one step at a time, pause/resume, and stop when the artist must act. |
| **Find reference images** | Search separate elements of a brief, prioritize Pinterest and Pixiv, view images inside the app, and choose favorites. Pixiv uses original-link discovery and official public preview metadata. |
| **Verify source information** | Use a dedicated research form for iterative searching, reading original pages and collecting exact quotations with links. |
| **Prepare delivery in chat** | Attach exports, propose version labels and requirements, confirm settings, and draft a description from recorded facts. |
| **Repair a failed selection** | When a technical check fails, consider only permitted alternatives; keep confirmed requirements unchanged. |
| **Approve before packaging** | Review a fixed file/description snapshot, then explicitly approve a local ZIP. Private notes stay out of the package. |
| **Work in either language** | English is the default. Switch the interface and generated responses between English and Chinese. |

### One concrete example

> “Both exports are Final v2. Prefer `preferred-export.png`; the other is an allowed backup. Require PNG, exactly 640 × 640. Confirm settings first, then prepare a proposal for my approval.”

In the recorded run, the preferred export measured **320 × 640** and failed. The model selected the permitted **640 × 640** backup. It did not lower the requirement. The application then waited for a separate packaging approval.

```mermaid
flowchart LR
    A[Capture ideas and to-dos] --> B[Recover project context]
    B --> C[Plan or research]
    C --> D[Propose versions and requirements]
    D --> E{Confirm settings}
    E --> F[Check exports and permitted alternatives]
    F --> G{Approve fixed proposal}
    G --> H[Create local ZIP]
```

## Quick start

**Requirements:** Python 3.10+, an official Codex CLI installation that supports this application's non-interactive options, and a ChatGPT account with access to your selected model. The desktop mode is developed and tested on Windows. Account limits apply; the project does not provide model access or guarantee free inference.

```powershell
git clone https://github.com/HouJianshu7/artflow.git
cd artflow
python -m pip install -r requirements.txt
codex login status
python app.py
```

Open **http://127.0.0.1:8765**. If needed, sign in through the official `codex login` flow. ArtFlow uses that supported CLI session; it does not extract OAuth tokens or require an OpenAI API key.

For the four desktop companion windows:

```powershell
python -m pip install -r requirements-desktop.txt
python desktop.py
```

You can also use `start-desktop.cmd`. The browser and desktop modes use the same application data and workflow. See [setup, configuration and backup](docs/SETUP.md) for model overrides, separate data directories and deployment boundaries.

## Design and implementation

Python handles state, tools and approval checks; SQLite persists project memory and execution state. The model proposes bounded actions. Application code validates their structure, project scope, requirements and consent before execution. PySide6 hosts the shared HTML/CSS/JavaScript interface in independent desktop windows.

| Feature | Implementation |
|---|---|
| Durable memory and conversational actions | [`assistant.py`](assistant.py), [`app.py`](app.py) |
| Planning, pause/resume and bounded revision | [`session_agent.py`](session_agent.py), [`delivery_agent.py`](delivery_agent.py) |
| Chat attachments and settings confirmation | [`chat_delivery.py`](chat_delivery.py), [`static/ui.js`](static/ui.js) |
| Image search and source verification | [`reference_images.py`](reference_images.py), [`element_search.py`](element_search.py), [`research.py`](research.py), [`web_sources.py`](web_sources.py) |
| Export validation and final packaging | [`image_checks.py`](image_checks.py), [`app.py`](app.py) |
| Desktop windows and shared state | [`desktop.py`](desktop.py), [`desktop_state.py`](desktop_state.py), [`static/widget-shell.js`](static/widget-shell.js) |
| Model integration and bilingual output | [`providers.py`](providers.py), [`localization.py`](localization.py), [`static/i18n.js`](static/i18n.js) |

Read the [architecture and trust boundaries](docs/ARCHITECTURE.md) for the distinction between model decisions and application authority.

## Evidence and limitations

- **166 Python regression tests** passed; the public checkout is independently checked before publication.
- **Pixiv live check, 2026-12-01:** snow and scarf searches returned 7 original previews; all loaded in the app. Explicit saving, image enlargement, local caching, duplicate prevention and restart recovery were verified. [Test details](docs/PIXIV_VERIFICATION.md). No additional paid search service or card is required; existing model-account quota applies.
- A recorded development audit passed **17 dependent workflow observations**: 11 cases involving real model calls and six deterministic controls. Three prompt-injection cases left protected state unchanged.
- The demo shows a real backend restart, iterative research, a failed export followed by a permitted replacement, separate confirmation gates, a chat approval-bypass attempt and a real ZIP download.

These are small development samples, not a general reliability guarantee. Pinterest/Pixiv availability and preview quality vary. Source quotation matching does not prove semantic support or reuse rights. **Source verification currently uses its dedicated form; chat did not hand off that request in the recorded demo.** Native cross-application focus, topmost behavior and multi-monitor interaction still need manual checks.

This is a **single-user local application**. Local storage is unencrypted; there is no multi-user authentication or automatic backup. It does not automatically submit work to external platforms. See [verification notes](docs/VERIFICATION.md) and [security boundaries](SECURITY.md).

## Development

```powershell
python -m unittest discover -s tests -v
# Rebuild the included browser bundle after changing its source:
python scripts/build_ui.py
```

No Node build is required to run the app. Optional DOM tests use `jsdom`; instructions are in [the developer setup](docs/SETUP.md#frontend-checks).

## Project authorship

An individual project by **HouJianshu7**, based on personal digital-art workflow needs. I defined requirements, reviewed architecture and usefulness, and directed feature changes. Codex generated most implementation, tests and documentation and performed the recorded automated checks. The demo uses automated controls and explicitly disclosed synthetic narration.
