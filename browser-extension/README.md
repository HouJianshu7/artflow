# ArtFlow Reference Collector

Use your normal Chrome or Edge profile and Google sign-in. ArtFlow never controls the login browser.

## Install once

1. Open `chrome://extensions` (Chrome) or `edge://extensions` (Edge).
2. Turn on **Developer mode**, choose **Load unpacked**, and select this folder (the one containing `manifest.json`).
3. Pin **ArtFlow Reference Collector** to the browser toolbar.

## Each search

1. Open Pinterest search/a Pin, or a Pixiv tag/artwork page, using your normal browser and login. Scroll to load the images you want.
2. Click the extension icon, then **Bring to ArtFlow**.
3. ArtFlow opens with a preview. Choose the destination project, uncheck unwanted pictures, and click **Import selected**. Repeated artwork links are deduplicated per project.

The extension collects up to 24 currently rendered, loaded image references per click. Scroll to another group and repeat for more. It does not crawl further pages or inspect artwork content.

If ArtFlow is not running, use **Save reference file**, start ArtFlow, and choose **Import reference file**. The default workspace is `http://127.0.0.1:8765/`; the popup supports another local port.

## Permissions and data

Only `activeTab` and `scripting` are requested. Collection runs after the user invokes the extension, on supported reference pages. It reads artwork links, titles and thumbnail URLs, not cookies, credentials, form fields, browser history or account settings. No background scripts, persistent website permissions, remote code or cloud service are used.

The handoff uses a URL fragment that is removed as soon as ArtFlow reads it; the fragment is not part of the HTTP request. Import requires a separate user click in ArtFlow. The backend validates platform URLs, matching thumbnail CDNs, payload limits and project scope. Imported candidates are not verified citations or a grant of copyright permission.

Google login remains a manual action in the normal browser. This extension does not disguise automation or bypass login challenges. Pixiv live access has not been verified in the development environment; platform markup may change.
