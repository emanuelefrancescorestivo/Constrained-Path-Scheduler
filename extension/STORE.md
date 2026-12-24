# The words for the Chrome Web Store

What the owner pastes in the store's form (the steps are in README.md). The name and the summary come from the
extension itself, in English, French, Italian and Spanish. Category: Education. Privacy policy:
https://repetita.eu/privacy. Pictures: `store/`.

## Description

**English.** You start a study session on Repetita, and Instagram, TikTok, Facebook, Messenger and WhatsApp Web wait
until you finish. Open one out of habit and you find a calm page: what time they are back, and the way back to your
session. Add YouTube, X and Reddit if they are yours. It starts and stops with your session: nothing to turn on. It
needs a free study plan on repetita.eu. It sees neither what you browse nor your plan, and sends nothing.

**Italiano.** Inizi una sessione su Repetita, e Instagram, TikTok, Facebook, Messenger e WhatsApp Web aspettano che tu
finisca. Se ne apri uno per abitudine trovi una pagina tranquilla: a che ora tornano, e la strada per la tua sessione.
Aggiungi YouTube, X e Reddit se sono i tuoi. Parte e si ferma con la sessione: non c'è niente da accendere. Serve un
piano di studio gratuito su repetita.eu. Non vede cosa navighi né il tuo piano, e non invia niente.

**Français.** Tu commences une séance sur Repetita, et Instagram, TikTok, Facebook, Messenger et WhatsApp Web attendent
que tu finisses. Tu en ouvres un par habitude ? Tu trouves une page calme : à quelle heure ils reviennent, et le chemin
de ta séance. Ajoute YouTube, X et Reddit si ce sont les tiens. L'extension démarre et s'arrête avec ta séance : rien à
allumer. Il faut un plan d'étude gratuit sur repetita.eu. Elle ne voit ni ce que tu visites ni ton plan, et n'envoie rien.

**Español.** Empiezas una sesión en Repetita, e Instagram, TikTok, Facebook, Messenger y WhatsApp Web esperan a que
termines. Si abres uno por costumbre encuentras una página tranquila: a qué hora vuelven, y el camino a tu sesión. Añade
YouTube, X y Reddit si son los tuyos. Empieza y termina con tu sesión: no hay nada que encender. Hace falta un plan de
estudio gratuito en repetita.eu. No ve lo que navegas ni tu plan, y no envía nada.

## Privacy practices

- **Single purpose.** Keep distracting sites closed while a focus session of the user's study plan runs.
- **`declarativeNetRequest`.** Sends the listed sites to the extension's own page while a session runs, with the browser's
  rules: the extension is not told which pages are opened.
- **`storage`.** Keeps, on this computer, until when the session runs, the address of the user's focus page, and the
  sites ticked in the popup.
- **`alarms`.** Lifts the rules when the session's time is over.
- **Host permissions.** The five sites that wait, so that their pages can be replaced and their open tabs moved; YouTube,
  X and Reddit are optional, each asked for when it is ticked. The content script runs on `repetita.eu/p/` alone and
  reads one attribute, the instant the session ends.
- **Remote code.** None.
- **Data collected.** None: nothing leaves the computer.
