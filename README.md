<p align="center"><img src="apps/web/public/icons/app-192.png" width="96" alt=""></p>

<h1 align="center">bibcat</h1>

<p align="center">
Every paper you read, kept and cited.<br>
Add it in one click, check its references, and have your library everywhere you work.
</p>

<p align="center">
<a href="https://github.com/nda111/bibcat/releases/latest"><img src="https://img.shields.io/github/v/release/nda111/bibcat?label=release&logo=github&color=17703a" alt="Latest release"></a>
<a href="https://bibcat.ghyeok.com/"><img src="https://img.shields.io/website?url=https%3A%2F%2Fbibcat.ghyeok.com%2F&label=bibcat.ghyeok.com&color=17703a" alt="The site"></a>
<a href="LICENSE"><img src="https://img.shields.io/github/license/nda111/bibcat?color=17703a" alt="Licence: AGPL-3.0"></a>
</p>

<p align="center">
<a href="https://bibcat.ghyeok.com/"><b>Open bibcat</b></a> ·
<a href="https://github.com/nda111/bibcat/releases/latest"><b>The extension</b></a> ·
<a href="https://hubcat.ghyeok.com/"><b>Your own server</b></a> ·
<a href="https://github.com/nda111/bibcat/issues">Report a problem</a>
</p>

<p align="center"><picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/demo-dark.webp">
<img src="docs/demo-light.webp" width="860" alt="bibcat in use: a library searched, a reference's citation copied in IEEE style, and a reference dragged into a collection">
</picture></p>

---

bibcat is a reference manager, like Zotero or Mendeley, that runs in the browser. Add papers by their DOI or arXiv
number, from the page you're reading, from BibTeX or RIS, or by dropping PDFs on it; sort them into collections and
tags; copy a bibliography in APA, IEEE, MLA, Harvard or Vancouver; and check that every reference is real and right.
It's free, there's no account, and your library stays in your browser. Connected to your own CSW Studio server, it's
the same in all your browsers instead.

It's one of the CSW Studio family: [tabcat](https://github.com/nda111/tabcat) keeps your tabs,
[pdfcat](https://github.com/nda111/pdfcat) reads and edits PDFs (and opens bibcat's), [dbcat](https://github.com/nda111/dbcat) has
your files, and [hubcat](https://hubcat.ghyeok.com) is the server they share.

## Getting started

Open <https://bibcat.ghyeok.com/> and press **Add** (<kbd>N</kbd>): paste a DOI or an arXiv number, one a line, or
some BibTeX. Or drop a `.bib`, `.ris` or CSL-JSON file, or PDFs, anywhere on the page. A PDF is looked up by the DOI
or title it says it has, and filed under that reference.

- **As an app.** Install bibcat from your browser's address bar to give it a window of its own.
- **Without a network.** Once you've opened bibcat, it works offline too (looking references up aside).
- **With the Chrome extension.** On a paper's page, a PDF, or pdfcat, press its button to add what's there, the PDF
  included, to the collection you choose. Install it by hand from the [latest release](https://github.com/nda111/bibcat/releases/latest)
  (see [below](#installing-the-extension-by-hand)).

### Installing the extension by hand

The extension isn't in the Chrome Web Store yet. It works in Chromium-based browsers: Chrome, Edge, Brave, Whale and others.

1. Download `bibcat-<version>-chrome.zip` from the [latest release](https://github.com/nda111/bibcat/releases/latest) and unzip it.
2. Open `chrome://extensions` (`edge://extensions` in Edge) and turn on **Developer mode**.
3. Click **Load unpacked** and pick the unzipped `bibcat` folder.

Keep the folder where it is: the browser loads bibcat from it. When a new version is out, replace the contents of your
`bibcat` folder with it and press **Reload** on bibcat in `chrome://extensions`. Your settings stay as they are.

## What you can do

**Collect.** By DOI (looked up at Crossref, then DataCite) or arXiv number, from the page you're on with the extension,
from BibTeX, RIS or CSL-JSON, from PDFs, or by hand. Each reference keeps its PDFs, tags, collections and a note.

**Sort.** Collections one inside another, and a reference in several; tags; search across titles, authors, venues,
tags and notes, or by year, type, tag, collection and files; sort by any column. Drag references onto a collection to
file them. **Tidy up** finds references that are in twice and merges them.

**Check.** Check every reference against Crossref, DataCite and Semantic Scholar: whether it exists, and whether its
title, authors, year and venue are right. Rest the pointer on one to check it alone. Get the results as a report in
Word, Excel, PDF, HTML or Markdown.

**Follow.** See what a paper builds on and what followed it, most cited or newest first, go on from one to the next, and add
those you want. Or see it drawn, by time or by topic; a collection's papers too. Looked up at OpenAlex, only as you open it.

**Cite.** Select references and press <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd>: the bibliography in a style,
copied with its formatting, and the in-text citation.

**Export.** BibTeX for LaTeX, RIS and CSL-JSON for other reference managers: a collection, a selection, or everything.

**Read.** Open a reference's PDF in [pdfcat](https://pdfcat.ghyeok.com/) with <kbd>Shift</kbd>+<kbd>Enter</kbd>, and
add from pdfcat to bibcat.

## Your library

Your library is kept in your browser, and on your CSW Studio server once you've connected one. Something is sent elsewhere only to look
references up: a DOI or arXiv number you add, the title of a PDF that has no DOI, when you check references, the
title, first author, DOI and arXiv number of those you check, the DOI or title of a paper whose related
works you open, and the DOIs of a collection you have drawn. See the [privacy statement](https://bibcat.ghyeok.com/privacy).

## Your own server

Run a CSW Studio server ([hubcat](https://hubcat.ghyeok.com/), with bibcat's plugin in it) and press **Account** in bibcat's
sidebar to connect. What that adds:

- **The same library in every browser.** References, collections, tags, notes and PDFs are kept on the server and synced, and
  what you change offline is sent when you're back. Account says if any PDFs are still to be sent.
- **PDFs among your own files.** What you attach is in My files on the server, where dbcat shows it: rename or move it there, and the
  reference follows. Attach one that's there already, or export references into a folder there. (From hubcat 1.5.0. On an older
  server, bibcat keeps PDFs by itself.)
- **Shared collections.** Share a collection with other accounts on the server, to read or to edit; what one changes, the others
  have. Its references and their PDFs go with it.
- **References sent as mail.** Send references to another account: they arrive in its mailbox, to add or not.
- **pdfcat.** pdfcat and bibcat reach each other through the server: open a reference's PDF in pdfcat, or add what you're
  reading in pdfcat to bibcat.

A bibcat-server 0.1's data moves in with `<name>-server migrate --from bibcat ~/.bibcat`.

## Questions and problems

Found a bug or have an idea? Tell us in [Issues](https://github.com/nda111/bibcat/issues).

## Working on it

```sh
uv sync                                  # Node.js, Playwright, corecat's server and bibcat's plugin, in .venv
export PATH=$PWD/.venv/bin:$PATH
npm install && npm run dev               # http://localhost:5174
npm run build && npm run build:test -w @bibcat/extension
python tests/run.py                      # the tests (the browser's, the hub's and the plugin's)
                                         # (pdfcat and before need more, or skip themselves: see each one's top)
```

One version for all of it, in the root `package.json`. Releases: set it, write its section of `CHANGELOG.md`, run the tests,
commit, and push the tag `v<version>`. GitHub builds the extension's zip and the plugin's wheel and puts them on the release
(`.github/workflows/release.yml`).

`apps/web` is the app, `apps/extension` the Chrome extension, `apps/plugin` bibcat's plugin for the CSW Studio server
(`bibcat-server`). The shared parts (the UI, the hub, the sync, the server) are [corecat](https://github.com/nda111/corecat)'s.

## Licence

© 2026 Yu Geunhyeok. [AGPL-3.0-only](LICENSE).

Anyone may use, change and distribute it. Who distributes a changed version, or offers it as a service over a network, has to
publish its source under the same licence. What you keep in bibcat, and what you export from it, comes with no conditions at all.

The name bibcat and its logo are not given by this licence: a changed version that's distributed has another name and logo.

The licences of the libraries, fonts and data bibcat is made with are in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).
