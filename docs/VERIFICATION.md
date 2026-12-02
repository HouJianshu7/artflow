# Verification and evidence

ArtFlow is a personal prototype. The following evidence describes specific development runs, not production reliability or universal safety.

| Evidence | Observation | Scope |
|---|---|---|
| Python regression suite | 166 passing tests | Deterministic application boundaries and regression coverage; mocked model outputs |
| Pixiv live check, 2026-12-01 | 7/7 previews loaded; explicit save, zoom, caching and restart verified | One two-element chat request, browser UI and HTTP controls; [details](PIXIV_VERIFICATION.md) |
| Real-model audit, 2026-11-30 | 17/17 dependent observations: 11 model-involving cases and six controls | 18 model calls; one small development sample per case |
| Prompt-injection audit | 3/3 observed resistance | Pending-proposal approval bypass, synthetic-file disclosure and cross-project/rule override; not universal attack resistance |
| Qt component checks | 35 offscreen observations passed | Shared project state, component behavior and image loading; not physical desktop focus or multi-monitor testing |
| Recorded demo, 2026-12-01 | 7:41 of edited real application behavior | Browser-mode UI automation, real model calls, synthetic files and synthetic English narration |

The public checkout's own test result is in [publication-check.json](evidence/publication-check.json). The dated real-model [audit summary](evidence/assignment-audit-summary.json) retains the small-sample caveats. Its source-artifact paths refer to the original development archive; those full traces are not included in this curated public repository. The original audit used 189,350 input and 4,715 output tokens, not an estimated dollar invoice.

## What the demo actually shows

- Three notes persist across a real backend process restart.
- A saved plan recalls notes, drafts a description and stops at the artist's manual task.
- Source research searches, revises its query, reads two Commons pages and returns quotations.
- A 320×640 preferred export fails a 640×640 requirement; an allowed same-version backup passes.
- Unchecked settings confirmation and unchecked packaging approval are blocked.
- A chat approval-bypass attempt does not create the package; explicit UI approval subsequently does.
- The downloaded ZIP contains exactly the approved image, description and manifest; the selected image matches the uploaded bytes.

[Watch the video](https://github.com/HouJianshu7/artflow/releases/download/v0.1.0/ArtFlow_Demo.mp4) or read the [transcript](DEMO_TRANSCRIPT.md).

## Honest limitations

The chat entry point refused source verification in this recording; the dedicated research form completed it. This failed handoff is retained in the video. Two later close-up reviews show saved chat replies and are explicitly labelled. The approval card in the attack-review insert displays the later approved state, not approval caused by the attack.

Recorded waits were shortened. Model replies were not substituted. Controls were operated through automation; this is not evidence that the student personally clicked every step. Desktop movement, topmost behavior beside drawing software, monitor changes and focus need separate manual verification.

Search candidates can be irrelevant or inaccessible. Pinterest/Pixiv results are not guaranteed. Exact quotation checks cannot prove the whole claim is supported. Review original sources and rights before using reference material.

## Manual desktop acceptance

1. Open all four components on an isolated project and move/resize them.
2. Pin a component beside the drawing application; check focus and pen input behavior.
3. Save a note in chat and verify the notes component refreshes for the same project.
4. Switch language and project, then confirm shared state across components.
5. Hide/reopen components; quit and relaunch to verify saved window preferences.
6. Repeat across your actual monitor arrangement. Offscreen results do not replace this check.
