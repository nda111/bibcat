# Changelog

What changed in each release of bibcat. The web app, the extension and the server plugin have one version together. The full notes,
with how to install and update, are on [GitHub Releases](https://github.com/nda111/bibcat/releases).

## 2.4.0 (2027-01-01)

**New**

- askcat can do what you can in bibcat. In every page, askcat's cat sits at the bottom right, wearing bibcat's mortarboard: click it,
  or press Ctrl+K (⌘K), and ask, about the references you've picked, the collection or tag you have open, or the whole library, with a
  few suggestions to start from. "Ask askcat" in a reference's details and in the menu of those picked opens the same window. While it
  works the cat shows what it's doing; a change it wants to make comes as one card, the references it would change marked in the list.
  Shown only where askcat can answer. Needs a server with corecat 1.13 and askcat.
- Every change askcat makes is asked first, as one card you approve in whole or in part (a box for each reference, or each field), and
  is one step to undo: from askcat's answer or bibcat's Undo (and done again with Redo). Anything you changed since is left as you made
  it, field by field. Erasing from the trash, leaving or ending a share and answering an invite can't be undone, and their cards say so.
- What askcat can do with your library, as you would in its pages:
  - Find references by the words of a topic, as you'd say it (hyphenated words by their parts too, abstracts, tags and notes read, the
    best matches first, and where each was found), by year, type, tag and whether it has a PDF; list a collection, a tag, the unfiled or
    the trash; read one in full with its PDF and notes; see the works it cites and those citing it (said to be outside your library).
  - Add by DOI or arXiv number, or from BibTeX, RIS or CSL-JSON, written in the chat or a file in your files, with a box for each, into a
    collection if you say. Those you have already are merged, overwritten, kept or added apart, as you choose, with what differs shown.
  - Change many fields of many references at once; fill in what they lack from their DOI or arXiv number; merge those that are there
    twice, as Tidy up does; tag, untag, and rename or delete a tag everywhere; file into or out of collections (out of all of them too);
    edit notes; trash, restore and erase.
  - Check references as the reference check does, and put them right from what was found, the check kept with them; search online
    (Crossref and Semantic Scholar); find a free PDF, as published first, else arXiv's, put in your files (AppData/bibcat/PDFs) and attached.
  - Attach a PDF from your files, and detach one (the file stays); export as BibTeX, RIS or CSL-JSON, into your files too; cite in APA,
    IEEE, MLA, Harvard or Vancouver (with bibcat open in your browser, whose citation styles it uses).
  - Make, rename, move (to any place among the others), merge and remove collections; organize the whole library, or split one collection into
    collections inside it, by one plan shown as one card: the collections before and after, a box for each part, each reference
    moved into its new collection, and how many were left as they were.
  - Share a collection, see who's in it, change what someone may do, take back an invite, let someone go, leave one, or stop sharing it;
    send references to someone's mailbox (the mail says it was sent with askcat); read your mailbox and answer an invite.
  - Each reference can be named by its title, or the start of its id, so a small model can name them right.
  What askcat looks up outside, the server asks (Crossref, DataCite, OpenAlex, Semantic Scholar, OpenReview, CVF, ACL Anthology, arXiv),
  sending only what it needs (an identifier, a title), and only public addresses, within a size and a time limit.
- References you add that your library has already are no longer skipped or added twice: bibcat asks, for each, whether to merge
  (fill in what yours lacks, keeping what it has), overwrite (the new details over yours), keep it as it is, or add it separately (as
  another edition), with one choice for all at the top, and shows what differs. Its notes, tags, collections and PDFs stay whichever you
  choose, and the whole add is one step to undo. This is so when importing a file, dropping a PDF, adding by DOI or arXiv number,
  adding related works, adding what pdfcat offers, and when askcat adds references.
- An address opens one reference: `#item=<id>` after bibcat's address, with the id bibcat gives other apps and askcat (pdfcat's "Open in
  bibcat" uses it). It's shown wherever it is, the trash too, picked and scrolled to.

**Fixed**

- BibTeX export: an arXiv preprint is `@misc` with its `eprint` and `archivePrefix`, not `@article` with no journal. In titles, a word a
  style mustn't lower-case is kept in braces (LoRA, BERT, GPT-3), and ordinary words no longer are; so in a venue's name ("Proceedings
  of {NAACL}-{HLT}"). A conference paper's publisher is `publisher`, not `organization`. askcat's export writes it the same way, with the
  same keys (Hu2021LoRA).
- A .bib file that starts with comments (lines beginning with `%`, as a script that tidies main.bib writes) is read: bibcat said it
  found no references in it.
- Server: a deleted account's PDFs can't come to the next account. They stayed in the server's data folder under the account's number, which
  the next account made could be given, and that account could then list and read them. Now they're put aside (`bibcat/gone` in the data
  folder, where bibcat reads nothing) and deleted a week later; so are those left by accounts deleted before the update. Each folder now says
  whose it is. Nothing in the database changes, so going back to 2.3.0 works. Where a new account had such a number before the update, check its files: what it was given stays.

## 2.3.0 (2026-12-18)

**New**

- The reference check looks at OpenReview too, for papers the others don't have (often conference papers without a DOI). Connected to
  your server only: OpenReview answers only its own site's pages, so your server asks it, sending the title alone.
- Related works of a paper OpenAlex doesn't know, with its PDF attached: its references are read from the PDF (as pdfcat reads them),
  and found at OpenAlex where they can be; the others are shown as the PDF writes them. What cites it isn't known then.
- It says how a paper went there too: "ICLR 2024 (Withdrawn)", "(Rejected)", "(Desk Rejected)" or "(Submitted)" beside the venue, as
  OpenReview has it.
- "Correct it as found" in the reference check puts right all that's off, not only what it was marked for: the venue, year, volume, pages,
  DOI and address, from the one record. It's offered for a confirmed one too, where a detail like that is missing or different.
- The reference check finds where a preprint came out: a paper known by its arXiv number is looked up at conferences and journals too,
  the earliest one taken, and that's said. "Correct it as found" then writes that edition, its arXiv number kept.
- "Check again" in the reference check is there whenever some aren't confirmed, the ones you marked yourself too, and can be pressed while
  the others are still being looked up.
- Searching finds a title whichever way its hyphens are written: "Selfslimmed", "self slimmed" and "Self-slimmed" are one, in your library,
  online, and in the reference check.
- References added from pdfcat go where you choose: your collections, several at once, or a new one. Needs a pdfcat that asks; with an older
  one, or with no server, the window that opens in bibcat has the same choice.
- "Find PDF" beside a reference's attachments looks for the paper where it's free to read, and attaches its PDF: as it was published first
  (CVPR, ICCV and WACV at CVF, ACL Anthology, NeurIPS, PMLR), and arXiv's if that can't be had, which it says. CVF, ACL and NeurIPS need
  your own server, which fetches the PDF from them. One that's only elsewhere is offered to be opened.
- A PDF it finds that's in your files already, whatever folder it's in, is linked, not put there twice. It stays when it's taken off the
  reference. This needs a server with corecat 1.8.
- A paper added from pdfcat can bring its PDF with it, attached to the reference. This needs a pdfcat that sends it.
- Where an attached file is kept is shown in its tooltip, no longer under its name all the time.
- "Correct all as found" in the reference check puts right every reference that has something off, in one step to undo.

**Fixed**

- The reference check no longer confirms what isn't as it's cited: another venue (a workshop's paper cited as the conference's), a venue left
  out, "Oral" or "Accepted by" beside it, a hyphen lost in the title ("mobilefriendly"), a surname cut short ("Horn" for "Van Horn"). What was
  checked before is checked again, but for what you marked yourself.
- "To the trash in dbcat too", after a file's taken off a reference, always puts it there: with bibcat open elsewhere too, it could say it was
  still used, and leave it.
- References read from a PDF keep a word's own hyphen where the line broke at it ("mobile-friendly").
- The list's head ends where the list does: with the details open, its last columns ran under its buttons and over the panel.
- A conference paper registered only as its preprint is corrected to a conference paper, not to a preprint of arXiv's.
- A reference's kind that came in Crossref's own word is now one that citation styles know.
- A paper in a conference's book is said to be out there ("Computer Vision – ECCV 2022"), not in the series it's printed in ("Lecture Notes in
  Computer Science"), in the reference check and where a reference is filled in by its DOI. Those checked before are checked again.
- The list's columns move together with the details' panel as it opens and shuts, when they're fitted to what's in them.
- A BibTeX book whose publisher has "and" in it ("Society for Industrial and Applied Mathematics") no longer breaks the list: it came
  in as two publishers. One already in a library is mended as it's read, and the mend is synced to your other devices. People written
  as plain text in CSL-JSON are read as one name.
- If drawing the page breaks all the same, bibcat says so instead of an empty page, with "Undo the last change" when a change made
  just then may be what did it, and "Load again".
- A reference list's entry whose title starts small ("k-means++: …") is read with that title, not with the venue as its title.
- References added from pdfcat are added once, however many bibcat pages are open: each page used to add them all. Asked again after a
  dropped connection, what you've thrown away since doesn't come back.
- A collection shared in one browser no longer disappears from your other open bibcat pages until they're loaded again.
- The count beside the heading glides when a collection's name gets shorter too, not only when it gets longer.

## 2.2.0 (2026-12-17)

Related works for every paper (a list, by time, by topic, and the wider field round it), opened from pdfcat too; "What's new" in the
sidebar; and the right-click menus in the order every CSW Studio app now shares. On corecat 1.7.0; the plugin works with corecat-server
1.6 or later.

**New**

- "Related works" in a reference's details opens a window on what the paper builds on and what followed it. See it as a list, most cited
  or newest first; "By time", what came before to the left and what followed to the right, with a line for each step of the way; or "By
  topic", in named groups. Press a paper to go on to its own, and Back to return.
- "Field" draws the wider field round a paper, two steps out: years across, and down, its strands, each named and in its own colour. Only
  the main lines are drawn; press a paper for all of its own.
- On a computer, "By time" is a window of five columns over the years, with < and > at its two ends: back, the past fills the window,
  then a column a press; on, the same with what followed. It slides, and the years at the top turn digit by digit. Only the lines among
  the five columns are drawn: they slide with the papers, and fade in and out as columns come and go.
- "Related works" in pdfcat opens this window for the paper pdfcat shows, without adding it to your library; "Add this paper" at its
  head adds it. Other apps can ask for it too.
- A picked paper's line at the bottom of a drawing fades in, from one paper to another, and away.
- Those in your library are marked. Adding others, one or several, asks where: the library, your collections, or a new one.
- Each paper stands in the year it came out at a conference or in a journal, the earliest of those; a preprint's year counts only where
  there's nothing else.
- "How these build on each other" in a collection's menu shows the same of the collection's own papers.
- All this is looked up at OpenAlex, and only as you open it: the paper's DOI is sent, or its title, and the titles of some papers found;
  for a collection, its papers' DOIs. What it knows can have gaps and mistakes, and the groups and strands are made automatically.

- "What's new" in the sidebar, with a lightbulb lit while there's news you haven't opened: a page for each new thing, and the
  earlier releases' in a list. It never opens by itself.
- One reference exported, to a file or to dbcat, is named by its title, not by the collection it was picked in.
- BibTeX in the Cite window, beside the styles: as it's exported, with `\cite{…}` for the text. Picked, Ctrl+C copies it too.

**Changed**

- The right-click and long-press menus follow one order in every CSW Studio app: open, then make or change, then copy and send, then
  select, then remove. A reference's menu has Related works; "Export ▸" opens To a file… or To dbcat…; Remove from this collection sits
  beside Move to trash. A collection's menu has "How these build on each other…" at its top.
- The same words as the other apps: "Delete permanently" in the trash (was "Delete for good"), and in Korean "휴지통으로 이동" and
  "완전히 삭제".

**Fixed**

- A paper handed over by pdfcat or the extension with only an arXiv number is looked up by it. One could come in named "arXiv:2508.10104v1
  [cs.CV] 13 Aug 2025". If you have such a reference, its details offer to put it right, and so do "Tidy up" and the reference check.

## 2.1.0 (2026-12-17)

Attached PDFs become your own files on your server, which dbcat, the new files app, shows; and bibcat is easier to use on a phone.
What's about dbcat needs a server on hubcat 1.5.0 or later. On an older one, PDFs go on being kept as in 2.0, and nothing has to be
done before updating it.

**New**

- On your server, attached files are your own files, in My files, where dbcat shows them, and a reference points at them. Renamed or
  moved there, or saved anew from pdfcat, the reference follows. One in the trash is said to be, with the days until it's deleted
  for good, and Restore.
- Attaching asks where to keep the file (AppData/bibcat/PDFs to begin with). "From dbcat" attaches one that's there already.
- Taken off a reference, a file stays in My files. Used nowhere else, it can go to the trash there too.
- "Export to dbcat" in the list's menu: the references picked, in any format "Export" has, into a folder there.

**Changed**

- A library of thousands opens and scrolls much faster, and takes much less memory.
- On a phone, a tap opens a reference. Holding one picks it, and each tap then picks one more or one less, with a bar for citing them,
  putting them in a collection or in the trash. Each row has a button for its menu, "Select" starts picking without holding, and a
  finger moving over the list only scrolls it. Undo and Redo are under More there.
- On a touch screen, Back closes what's open or picked, the latest first, before it leaves bibcat. A dialog opens without the keyboard.
- Drawing a box over the list picks just what's in the box, and the details wait till it's let go. Escape leaves what was picked as it was.
- The sidebar is the same as every CSW Studio app's.
- Account says "synced" only once your PDFs are on the server too.

**Fixed**

- A PDF attached but not yet on your server is no longer lost as you sign out or switch accounts: it's kept in that browser for that
  account alone, and sent once it's signed in there again.
- Shared collections no longer vanish from a browser as its account is switched in another tab and back. A browser that lost them has
  them back as bibcat opens.
- The arrow keys no longer bounce the whole list.
- Someone who may edit a shared collection could put HTML of their own into the citation window of the others in it, and into what they
  copied from there. Only a citation's own formatting gets there now.
- What others write into a shared collection is held to more besides. A link opens only a web page, an attached page (HTML, SVG) is
  downloaded and not opened, and a reference that isn't written as one is left out, and said to be.
- With your space or the server's disk full, a PDF is no longer sent on regardless: it stays in your browser, and is sent once there's room.

**Good to know**

- As a server is updated, the PDFs attached before are put in My files, each named by its reference's title, and bibcat shows that name
  from then on. The old copies stay where they were, so those PDFs take room twice on its disk. With too little room left, the rest
  are read from where they were, and it's tried again each day.
- A server updated can't simply go back: its database is changed as it first starts. hubcat's notes say how to return to the copy made
  just before; what was added since isn't in it.
- In a shared collection, the others read its PDFs only in bibcat. If the owner puts one in the trash, they can't read it any more.
- The browser's own find (Ctrl+F in its menu) sees only the part of a long list near the screen. bibcat's search looks through all of it.

## 2.0.5 (2026-12-14)

**Changed**

- On corecat 1.5.1: on a phone, a list pulled past its top or end gives again, and a touch is a scroller's only if it goes its way.
  The plugin now needs corecat-server 1.5.1 or later.

## 2.0.4 (2026-12-14)

**Changed**

- On corecat 1.5.0: the plugin says where bibcat's releases are (`repo`), so a server's management command (hubcat's `hubcat`) can
  tell of a newer bibcat. The plugin now needs corecat-server 1.5.0 or later.

## 2.0.3 (2026-12-14)

**Fixed**

- The Cite and Export dialogs keep what they show as they close, instead of going empty ("Cite 0") while they fade out.

## 2.0.2 (2026-12-14)

**Changed**

- References in a shared collection are marked in a column of their own ("Shared", beside "Checked"), so every title starts in the
  same place; on a phone, the mark stays before the title.

**Fixed**

- The shared mark (in the list, and the collection's icon) shows only while someone else is in the collection or asked: one whose
  sharing ended, or that everyone else left, is unmarked.

## 2.0.2 (2026-12-14)

**Changed**

- References in a shared collection are marked in a column of their own ("Shared", beside "Checked"), so every title starts in the
  same place; on a phone, the mark stays before the title.
- On corecat 1.4.0: in the mailbox, an answered invite's buttons (and Add's) fade into the word.

**Fixed**

- The shared mark (in the list, and the collection's icon) shows only while someone else is in the collection or asked: one whose
  sharing ended, or that everyone else left, is unmarked.

## 2.0.1 (2026-12-14)

**Fixed**

- PDFs attached in a browser now reach your server whenever they can: as bibcat opens connected, when it's back from offline, a few
  minutes on, and right after they're attached, trying again until they're there. Those attached before connecting are sent too.
  Account says how many are still to go, with Send now.
- A PDF attached to a reference in a shared collection can be opened by the others in it.
- A PDF that's neither in this browser nor on your server no longer just fails in pdfcat: the paper is opened from where it's published
  (its address or DOI) instead, and that's said.

## 2.0.0 (2026-12-13)

bibcat made on the CSW Studio apps' shared core ([corecat](https://github.com/nda111/corecat)), with the same tools and the same look as
tabcat and pdfcat. Your library stays in your browser, as before. (Before this came 0.1.0, bibcat's first release; there was no 1.x.)

**New**

- **One account for the CSW Studio apps.** bibcat's new **Account** (in the sidebar) connects it to your own CSW Studio server, through
  [hubcat.ghyeok.com](https://hubcat.ghyeok.com/): one connection for tabcat, pdfcat and bibcat in this browser. Your library and its
  PDFs are then the same in all your browsers.
- **The first connect asks** what to do with this browser's library if your account has one too: import it as a collection of its own,
  keep it aside, merge it, or replace your account's. What's kept aside can be imported later, from Account.
- **Shared collections.** Share a collection with other accounts on your server (its menu → Share…), each as a viewer, an editor or a
  manager: it's the same for everyone in it, with its references and the collections inside it. Collections shared with you are listed
  apart; leave one from its menu. A reference put into a shared collection from your own library is copied there.
- **Send references to another account.** Select references → Send to an account… (<kbd>S</kbd>), with a note. They arrive in the
  other account's **Mailbox**, beside sharing invitations, and are added to its library only as it chooses.
- **pdfcat and bibcat reach each other through your server**, or through the hub between tabs of this browser: pdfcat's "Add to bibcat"
  adds the references at once, and bibcat's "Open in pdfcat" opens a paper from where it's published, without the extensions.

- **Tidy up** finds references there twice in each part of the library on its own (your own, and each shared collection), and you tick
  those to move to the trash.
- References in a shared collection are marked in the list (a small people mark before the title).

**Changed**

- bibcat-server is now a plugin of the CSW Studio server (`bibcat-server`, bundled by hubcat), not a server of its own. A bibcat-server
  0.1.0's accounts, library and PDFs move in with `<name>-server migrate --from bibcat ~/.bibcat`.
- Disconnecting takes your account's library and its PDFs out of this browser (your server still has them). Changes not sent yet are
  kept for your account, and sent when you connect again.
- The extension no longer links servers of your own ("Linked addresses"): the apps reach each other through your server instead. What
  0.1.0 kept for that is removed as it updates.
- The fonts are the CSW Studio apps' own (Archivo and Pretendard), kept with bibcat, never fetched from elsewhere.
- Dragging works as in the other CSW Studio apps: what you drag is carried itself, see-through, its place left empty; let go, it glides
  into place, and Escape puts it back.
- The extension always adds to bibcat.ghyeok.com: it no longer asks where bibcat is.
