# Changelog

What changed in each release of bibcat. The web app, the extension and the server plugin have one version together. The full notes,
with how to install and update, are on [GitHub Releases](https://github.com/nda111/bibcat/releases).

## 2.1.0 (not yet released)

**New**

- Attached files are your own files on your server, in My files, where dbcat shows them, and a reference points at them. Renamed or
  moved there, or saved anew from another app, the reference follows. Those attached before are put there as the server first starts
  (the same file there already is that one); the old copies stay where they were.
- Attaching asks where to keep the file (AppData/bibcat/PDFs to begin with). "From dbcat" attaches one that's there already.
- A file in the trash is said to be, with Restore. Taken off a reference, a file stays in dbcat; used nowhere else, it can go to the
  trash there too. In a shared collection, the others read its PDFs only in bibcat.
- "Export to dbcat" in the list's menu: the references picked, as BibTeX or RIS, into a folder there.

**Changed**

- The sidebar is every CSW Studio app's: the same head, rows and foot.
- Drawing a box over the list to pick several draws just that box, and nothing else moves until it's let go: the details open or close
  once then, not each time the pointer passes over one. Escape leaves what was picked as it was.
- The list's rows take on their colour smoothly as they're hovered and picked.
- A library of thousands opens and scrolls as quickly as a small one: what's in a row is in the page only near sight. The browser's own find
  (Ctrl+F in its menu) sees only those; bibcat's search looks through all of them.
- On a phone, a finger does what it does in dbcat: a tap opens a reference, holding one picks it, and each tap then picks one more or one
  less, with a bar for citing them, putting them in a collection or in the trash. Each row has a button for its menu, "Select" starts
  picking without holding, and a finger moving over the list only scrolls it. Undo and Redo are under More there.
- On a touch screen of any width, Back closes what's open or picked, the latest first, and leaves the collections gone into one by one,
  before it leaves bibcat. A dialog opens without the keyboard.

**Fixed**

- The arrow keys no longer bounce the whole list, but at its ends.
- A PDF attached but not yet on your server is no longer lost as you sign out or switch accounts: it's kept for that account alone, and
  sent once it's signed in here again.
- Shared collections no longer vanish from a browser as its account is switched in another tab and back, nor is the server asked about
  them over and over meanwhile. A browser that lost them has them back as bibcat opens.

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
