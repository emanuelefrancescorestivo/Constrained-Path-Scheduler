// The timers of a page kept in sight as a video over the other apps (float.js, DECISIONS.md D358): a browser slows
// those of a page nobody sees down to one a minute, not a worker's. Asked for [id, milliseconds, again and again?],
// it says the id when the time comes; [id] alone takes one back.
const going = new Map();
onmessage = ({ data: [id, ms, again] }) => {
  clearInterval(going.get(id));
  going.delete(id);
  if (ms === undefined) return;
  going.set(id, again ? setInterval(() => postMessage(id), ms) : setTimeout(() => { going.delete(id); postMessage(id); }, ms));
};
