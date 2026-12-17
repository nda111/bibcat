# Changelog

What changed in each release of bibcat. The web app, the extension and the server plugin have one version together. The full notes,
with how to install and update, are on [GitHub Releases](https://github.com/nda111/bibcat/releases).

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
