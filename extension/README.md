# Repetita: Focus (browser extension)

While a focus session of a study plan runs, this extension sends Instagram, TikTok, Facebook,
Messenger and WhatsApp Web to a calm page that says when they are back, and YouTube, X and Reddit
too if they are ticked in its popup (DECISIONS.md D198, D321).

How it knows: every page of a plan carries `data-focus-until` on its `<body>`, the instant the
session under way is taken to end, or nothing. `content.js` reads that attribute on the plan's
pages and nothing else. `background.js` then turns on the browser's own blocking rules
(`declarativeNetRequest`) until that instant, or until a page of the plan says no session runs.
The extension never sees what is browsed, and sends nothing anywhere. A site ticked in the popup is
asked of the browser then, alone, and given back when it is unticked.

## Try it (Chrome, Edge, Brave)

1. Open `chrome://extensions`, turn on Developer mode, choose "Load unpacked" and pick this folder.
2. Open a plan on repetita.eu (or on the demo, or `localhost`), start a session in Focus, then open
   instagram.com.

## Publish it (the owner's steps, once)

1. `python extension/pack.py` writes `repetita-focus-<version>.zip` in this folder: without the demo
   and `localhost`, and without these notes.
2. A developer account on the Chrome Web Store costs 5 dollars, once
   (https://chrome.google.com/webstore/devconsole).
3. "New item", the zip, then the words of `STORE.md` and the pictures of `store/` in the form.
4. Once it is listed, its address goes in `EXTENSION` (`src/cps/shield.py`): the app then offers it to
   whoever opens "Your apps wait while you study" on a computer.

Edge and Brave take extensions from the Chrome Web Store. Firefox takes the same files with a
`browser_specific_settings` id; it has not been tried.
