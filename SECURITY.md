# Security boundaries

ArtFlow is intended for one trusted user on a local computer. It binds to loopback and validates Host/Origin/request tokens. Do not expose it publicly or treat these checks as multi-user authentication.

The application validates model output and project-scoped identifiers, restricts public-source fetching, separates settings confirmation from final approval, and checks fixed proposals and source hashes before packaging. Source text and notes are untrusted data.

Local SQLite data and uploaded files are unencrypted. Automatic backups, malware scanning and protection against malicious local processes are not implemented. Account credentials belong to the official Codex CLI and must never be committed. A model account is required for model-backed features.

If you report a problem, use a minimal synthetic reproduction. Do not put real credentials, private artwork or personal notes into an issue or attachment.
