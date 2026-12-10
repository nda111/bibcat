The first release of the bibcat extension: add the paper you're reading to [bibcat](https://bibcat.ghyeok.com/) in one click.

It isn't in the Chrome Web Store yet, so it's installed by hand for now. It works in Chromium-based browsers: Chrome, Edge, Brave, Whale and others.

## Install

1. Download `extension-v0.1.0.zip` below and unzip it.
2. Open `chrome://extensions` (`edge://extensions` in Edge) and turn on **Developer mode**.
3. Click **Load unpacked** and pick the unzipped `bibcat` folder.

Keep the folder where it is: the browser loads bibcat from it. To update later, replace the folder's contents with a newer release's and press **Reload** on bibcat in `chrome://extensions`. Your settings stay as they are.

If you loaded bibcat from a build of your own before, remove that one: this is a separate extension, with an ID of its own.

## What it does

- **Add the page in front**: on a paper's page it reads the DOI, arXiv number or the page's citation tags; on a PDF it adds the PDF with its reference; on [pdfcat](https://pdfcat.ghyeok.com/) it adds the documents you tick. Pick the collection, press **Add to bibcat**, and the tab you're on stays in front.
- **Right-click** a page, a link or selected text to add it the same way.
- **Your own server**: in the button's window, under **Where bibcat is**, enter your [bibcat server](https://github.com/nda111/bibcat/blob/main/apps/server/README.md)'s address to add to it instead of bibcat.ghyeok.com.
- **The CSW Studio family**: pdfcat's **Add to bibcat** goes to the same bibcat as the extension. Apps of the family on servers of your own can be linked in the extension's settings (right-click the button → **Linked addresses**), and **Find** lists the others running on the same computer.

The extension reads the page you're on only when you use its button or its menus. See the [privacy statement](https://bibcat.ghyeok.com/privacy).
