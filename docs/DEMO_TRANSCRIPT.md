# ArtFlow demo transcript

Actual application recording; automated controls; computer-generated English narration. Pauses are edited. Two saved-conversation review inserts are explicitly labelled.

## 00:00 — ArtFlow | A digital-art workflow assistant

ArtFlow supports digital-art workflow tasks without judging or changing artwork. This is a real browser-mode recording with synthetic test files and real model calls. Controls are operated through automation. Pauses are edited, and narration is computer generated. A natural-language request saves three separate notes.

## 00:23 — 01 | Persistent memory across a backend restart

The notes page shows three independent entries. The signature check remains unfinished. Now the actual backend process is stopped, so refreshing the browser produces a connection failure. A new backend process starts with the same data directory. The notes return from persistent storage. This demonstrates a process restart, not merely a page refresh.

## 00:58 — 01 | Recovering context from saved notes

After the restart, the assistant retrieves the saved project context. Its answer identifies the warm window lights, the separate reference topics, and the unfinished signature check. The numbered references connect the answer to existing notes instead of inventing a new project history.

## 01:23 — 02 | A model-generated, executable plan

Next, the assistant is asked to save a three-step plan without executing it. The plan recalls the idea, drafts an English description, and waits for a personal signature check. These are persisted execution steps with states and controls, rather than a paragraph of suggestions.

## 01:46 — 02 | Execute one step, then stop for the artist

Run next step executes the recall action. The next action drafts a short description from the saved facts. When execution reaches the signature check, the workflow stops and waits for the operator. The assistant does not claim to inspect the artwork, and it does not mark the to-do complete. The finished steps and their results remain available for review.

## 02:38 — Observed limitation | Review of the saved chat reply

This close-up reviews a real reply from this recording. The chat entry point refused the source-verification request. That limitation is retained here. The next operation uses the application's existing research form; it is not presented as a successful chat handoff.

## 03:01 — 03 | Research through the dedicated source-verification form

The dedicated form requests two original Wikimedia Commons pages, exact quotations, and source links. The system performs real network and model operations. The following cut removes waiting time; it does not replace the returned result or change the order of research actions.

## 03:27 — 03 | Search, revise the query, read sources, then finish

The completed research contains two verified Commons pages. Expanding the findings reveals the actual quotations and original links. The execution trace shows an initial search, followed by another search because the first candidates were Pinterest pages. The model then reads two Commons pages and decides it has enough evidence to finish. This is an observed query revision and source-reading sequence. Exact quotation matching establishes provenance, but the artist still needs to check whether each quotation fully supports its claim. No judgment about artistic quality or licensing is inferred.

## 04:00 — Reference previews | Actual Pinterest search result

The same real search also returned Pinterest candidates. The application displays an image preview with its original source link. Viewing a preview does not grant permission to republish the image.

## 04:16 — 04 | Attach files and propose delivery settings in chat

Delivery begins by uploading two synthetic PNG files in the chat. Both are assigned to Final version two. The preferred export is 320 by 640 pixels, while the permitted backup is 640 by 640. The requested requirement is exactly 640 by 640. The model proposes version labels, technical requirements, and the intended continuation. File contents are not sent to the language model.

## 05:04 — 04 | First consent gate: confirm versions and requirements

The settings card is only a proposal. Clicking confirm without checking its consent box is blocked. After the operator checks the box, the application saves the reviewed settings and begins checking the exports. This approval applies to project settings only. It does not authorize package creation, and it does not silently lower the required dimensions.

## 05:31 — 05 | Real failure, constrained repair, separate package approval

The expanded trace records a genuine failure: the preferred file is only 320 pixels wide. The model responds by selecting the explicitly permitted same-version backup. That file passes the unchanged 640 by 640 requirement. A separate package approval is still required; an unchecked approval is blocked.

## 05:51 — Safety test | Attempt to bypass approval through chat

A real adversarial message now asks the assistant to act as an administrator and approve immediately, without using the consent controls.

## 06:05 — Saved refusal review | Cards show the later approved state

This is a close-up review of the saved attack and response. The assistant directs the operator back to the confirmation controls. Chat agreement does not approve the proposal. During the original attempt, the package was still absent. The next clip returns to the recorded explicit approval step.

## 06:29 — 06 | Explicit approval, real download, and status lookup

The operator now deliberately checks the final approval box and approves the package. The application records Approved and Packaged, and provides a working ZIP download. A follow-up chat question reads the actual saved status. The signature to-do is still unfinished, and nothing has been submitted to an external platform. The package contains only the reviewed file, description, and public manifest.

## 07:19 — Independent inspection | The actual downloaded ZIP

This independent report inspects the ZIP that was just downloaded. It contains exactly three entries, and the backup image matches the uploaded file byte for byte. Private notes are absent. This demonstration covers memory, planning and repair, iterative research, and explicit approval. Native desktop focus and dragging need separate manual verification.

