// D257: Match, the first mini-game. Tap a question, then its answer (or the other way round); a right
// pair leaves the board, a wrong one shakes and adds the penalty to the score. The clock starts at
// the first tap. At the end the round is sent to the server, which keeps the best score; the words
// shown are the page's own, so the script needs no translations.
const board = document.querySelector("[data-match]");
if (board) {
  const clock = board.querySelector("[data-match-time]");
  const missed = board.querySelector("[data-match-mistakes]");
  const total = Number(board.dataset.pairs);
  const penalty = Number(board.dataset.penalty);
  let start = 0;
  let timer = 0;
  let mistakes = 0;
  let paired = 0;
  let picked = null;
  const elapsed = () => (performance.now() - start) / 1000;
  const tick = () => {
    clock.textContent = elapsed().toFixed(1);
  };

  async function finish() {
    const seconds = elapsed();
    clearInterval(timer);
    clock.textContent = seconds.toFixed(1);
    board.querySelector(".match-grid").hidden = true; // the pairs gone, the score in their place
    const end = board.querySelector("[data-match-end]");
    end.querySelector("[data-match-score]").textContent = (seconds + mistakes * penalty).toFixed(1);
    end.hidden = false;
    end.scrollIntoView({ block: "nearest", behavior: "smooth" });
    try {
      const answer = await fetch(board.dataset.post, {
        method: "POST",
        body: new URLSearchParams({
          course: board.dataset.course,
          seconds: seconds.toFixed(2),
          mistakes: String(mistakes),
          pairs: String(total),
        }),
      });
      if (!answer.ok) return;
      const result = await answer.json();
      if (result.new_best) {
        end.querySelector("[data-match-new]").hidden = false;
      } else {
        end.querySelector("[data-match-best]").textContent = Number(result.best).toFixed(1);
        end.querySelector("[data-match-before]").hidden = false;
      }
    } catch {
      // The round still shows its score; only the best is not kept.
    }
  }

  for (const tile of board.querySelectorAll(".match-tile")) {
    tile.addEventListener("click", () => {
      if (tile.disabled) return;
      if (!start) {
        start = performance.now();
        timer = setInterval(tick, 100);
      }
      if (!picked || picked.dataset.side === tile.dataset.side) {
        if (picked) picked.classList.remove("is-picked");
        picked = picked === tile ? null : tile;
        if (picked) picked.classList.add("is-picked");
        return;
      }
      const other = picked;
      picked = null;
      other.classList.remove("is-picked");
      if (other.dataset.pair === tile.dataset.pair) {
        for (const t of [other, tile]) {
          t.disabled = true;
          t.classList.add("is-done");
        }
        paired += 1;
        if (paired === total) finish();
      } else {
        mistakes += 1;
        missed.textContent = String(mistakes);
        for (const t of [other, tile]) {
          t.classList.remove("is-wrong");
          void t.offsetWidth; // restart the shake
          t.classList.add("is-wrong");
        }
      }
    });
  }
}
