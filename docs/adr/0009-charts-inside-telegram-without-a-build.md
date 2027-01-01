# The charts are a plain page opened inside Telegram

The charts open inside Telegram, at the right club, with nothing to install. They are a static page on
the bot's own worker, so there is no new service, and it also works in any browser.

There is no build step: the browser runs the files as they are, and three.js and the fonts are copied
into the repository. The only outside script is Telegram's own, loaded only inside Telegram. The page reads `data/*.json` from this public repository instead of from an API.

**Consequences**
- The commands keep answering in text. The page adds to the chat and does not replace it.
- Updating three.js means replacing a file by hand.
- Anyone with the address can open the page, so it may only show public data about clubs.
- If the repository becomes private, the page loses its data.
- Telegram allows one button next to the message box, and it stays as the list of commands.
