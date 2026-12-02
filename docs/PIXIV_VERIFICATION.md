# Pixiv discovery and preview verification

Date: 2026-12-01. This is a small live development check, not a general search reliability benchmark.

## What changed

The old image-index-only route returned no valid Pixiv works for snow, scarves or Hatsune Miku in the baseline check. A direct original-page import also dropped Pixiv's `embed.pixiv.net/artwork.php` social preview and incorrectly reported that the original provided no preview.

Pixiv now uses bounded public **web search to discover original artwork links**, followed by an independent read of the **original Pixiv page**. Public editorials or artist posts can supply a discovery link; their repost images are not used. The trace retains discovery URLs and original-page metadata. Pinterest keeps its image-index route.

The preview validator accepts only the official embed host and `/artwork.php` endpoint, a numeric `illust_id`, and an optional numeric `mdate`. The artwork ID must match the source page. Downloads retain public-address validation, DNS pinning, redirect checks, image format and size limits. Third-party source text cannot authorize operations.

No paid search provider, API key, new subscription or payment card is introduced. Model calls use the existing official Codex CLI login and its available account quota. This does not grant model access to users whose accounts lack it.

## Live results

Request: “Find references only on Pixiv: snow scenery and scarves. Search them as two independent elements and show candidates for me to choose.”

| Check | Observed result |
| --- | --- |
| Real chat-to-search handoff | Completed in 28.62 seconds |
| Snow group | 4 original Pixiv candidates |
| Scarf group | 3 original Pixiv candidates |
| Actual browser image decoding | All 7 loaded, each 1200 × 630 |
| Image enlargement | Official preview loaded in the image dialog |
| Before explicit selection | 0 saved references |
| Save from the chat card | 1 reference appeared on the project board |
| Cached preview enlargement | Loaded from the local `/reference-image/…` route |
| Repeat save through HTTP | Still 1 record with the same ID |
| Cross-project candidate save | Rejected with HTTP 400 |
| Direct original-link import | Completed with a cached image |
| Actual backend stop/start | Saved record and cached image hash survived |
| Browser reload after restart | Saved state remained visible |

The saved JPEG was 197,866 bytes. Its SHA-256 was `823441f132693dbc364f1c2af121127fd2f53c8f53b891690d9f6abebd13546b`. Compact, non-private evidence is in [pixiv-live-check.json](evidence/pixiv-live-check.json). Images themselves are not included in this report.

The live request entered through the HTTP chat endpoint with the actual model; UI automation then inspected images, opened the zoom dialog, clicked Save in the browser workspace, and selected the Pixiv board filter. API controls separately tested duplicate saves and project isolation. The standalone component preview displayed images, but saving there requires its native desktop bridge; browser saving was tested in the full workspace. Native desktop window focus/drag behavior was not retested.

## Regression coverage

- 166 Python tests passed, including 8 new Pixiv cases for endpoint restrictions, source-ID binding, redirects, metadata reads and caching.
- DOM suites passed for official Pixiv previews, the reference component, element grouping and bilingual UI.
- Deterministic tests use mocks; the live observations above used real search, original metadata, images and application storage.

## Remaining limits

These are official **social previews**, not original-resolution downloads. Relevance is based on text; the artist judges the pictures. A working preview does not establish reuse permission. Search coverage, public metadata and account quota can change. Login-only or restricted works may remain unavailable; no access-control bypass is implemented. Empty results remain explicit and do not create fake candidates or automatic favorites.
