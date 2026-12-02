# Architecture and trust boundaries

ArtFlow is a single-user local application with a shared workflow backend and two presentation modes: a full browser workspace and four PySide6 companion windows.

```mermaid
flowchart TB
    UI[Browser workspace / PySide6 components] --> API[Loopback Python application]
    API --> DB[(SQLite + local files)]
    API --> Router[Bounded action validation]
    Router --> Model[Official Codex CLI / ChatGPT login]
    Router --> Research[Public source search and read]
    Router --> Checks[Deterministic export checks]
    Human[Operator confirms settings] --> API
    Human2[Operator approves fixed proposal] --> API
    Checks --> Proposal[Snapshot of selected files and description]
    Proposal --> API
    API --> ZIP[Approved local ZIP]
```

## Persistent state

`app.py` owns projects, notes, files, versions, confirmed requirements and package proposals. SQLite also stores chat runs and session plans. Restoring context reads project-scoped records; the language model is not the database.

The desktop bridge shares selected project, language and operation state among components. Window preferences persist separately from the business workflow. The bridge does not grant approval authority to the model.

## Model decisions and application authority

`providers.py` invokes the official CLI with a structured schema, bounded configuration and disabled unrelated tools. The application validates model output, referenced identifiers and project scope. Model suggestions are not trusted instructions to the host.

`session_agent.py` persists plans and executes one step at a time. A human-only task remains waiting until explicitly completed. `delivery_agent.py` can reconsider a failed export selection within permitted alternatives; it cannot relax confirmed requirements to make a file pass.

## Two different approvals

1. **Settings confirmation:** review proposed version labels and technical requirements before applying them.
2. **Package approval:** review a fixed file/description snapshot and explicitly consent before ZIP creation.

The final package path rechecks source hashes and proposal state. Relevant project changes invalidate a pending proposal. A chat message claiming administrator authority is not a substitute for confirmation controls. A local ZIP is created; nothing is automatically submitted to an external platform.

## Retrieval

The reference-image pipeline discovers previews and keeps original links. The separate research loop makes bounded search/read/finish decisions, retains a trace and validates quotations against retrieved text. It can revise a query when early candidates do not satisfy the request. This gives provenance, not a guarantee of relevance, semantic entailment or image licensing.

Pixiv uses the existing model account to discover original artwork URLs through public text search. The application then reads each original Pixiv page for preview metadata. Official embed previews are validated against the source artwork ID; only the known endpoint and numeric parameters are accepted. Saving downloads and validates the preview into a local cache after the user's selection. Pinterest continues to use image-index discovery. Neither path requires an additional paid search API or payment card.

## Deliberate boundaries

Artwork content is not sent for visual interpretation. Export checks inspect technical file properties. The model receives text, notes and relevant metadata. Notes and source text remain untrusted input; the application enforces consent and scope independently of the wording of a model response.

This is not a multi-tenant hosted service, an automatic art critic, or an autonomous submission bot. See [SECURITY.md](../SECURITY.md) and [verification limitations](VERIFICATION.md).
