# The iPhone shortcut: trying it, publishing it

For the owner, once (DECISIONS.md D321). An iPhone keeps the student's apps closed with a shortcut that only an iPhone can
make: the app shows its steps to the owner's account alone until the shortcut has a link.

## Try it (five minutes, on an iPhone)

1. In the app, from the owner's account: Focus, then "Keep Instagram, TikTok, Facebook, WhatsApp away".
2. Step 1 there: make the shortcut, four actions, with the address the page copies.
3. Step 2: the automation, on Instagram to begin with.
4. Step 3: "Try it now", then open Instagram.

Worth writing down: does the phone go back to the Home Screen, and how long Instagram stays on the screen; does it ask for
anything the first time; which names on the iPhone differ from the page's, and the iOS version. If "Go to Home Screen" does
nothing, take it out of the "If" to see whether it works alone (Apple's forum has both reports).

## Publish it

Names in brackets are the Italian ones, from Apple's guide (read on 2026-12-24).

1. In Shortcuts (Comandi Rapidi), on the shortcut: the three dots, the "i", Setup (Configura), Add New Question (Aggiungi
   nuova domanda), the URL of "Get Contents of URL". Its text (Testo domanda): "Paste your address from Repetita". The
   address already in the field is cleared when the shortcut is shared, says Apple's guide: open the link on another
   device, or signed out, to see that it is.
2. The share button, Copy iCloud Link (Copia il link di iCloud).
3. The link goes in `SHORTCUT`, in `src/cps/shield.py`. From the next deploy every student with an iPhone sees the steps.

The browser extension is published on its own: `extension/README.md`.
