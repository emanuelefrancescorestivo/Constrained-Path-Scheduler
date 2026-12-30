"""Whether Anki itself opens the package of flashcards this app writes (DECISIONS.md D391), and what it finds.

    python -m venv /tmp/anki && /tmp/anki/bin/pip install anki    # Anki's own library, apart: no dependency
    /tmp/anki/bin/python benchmarks/anki_opens.py

A deck is written by `cps.anki`, imported into an empty collection by Anki, and read back: the decks, the
fields, the topic, the photo, when each card comes back, FSRS's stability and difficulty, and the answers.
Then the same deck with one answer changed is imported again: it must bring the card up to date, not add
another. Run when `cps/anki.py` changes. Anki 26.11 was the version tried.
"""

from __future__ import annotations

import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from anki.buildinfo import version
from anki.collection import Collection, ImportAnkiPackageOptions, ImportAnkiPackageRequest

from cps import anki as ours

PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc0000003"
    "01010018dd8db00000000049454e44ae426082"
)
DAY = timedelta(days=1)


def deck(now: datetime, back: str) -> list[ours.Note]:
    """Three cards: one known well, with a photo; one never answered; one whose day is past."""
    return [
        ours.Note(
            id="one",
            deck="Algebra 3",
            front="What is an eigenvalue of $A$ if $a<b$?",
            back=back,
            created=now - 40 * DAY,
            topic="Forma di Jordan",
            front_photo="photo.png",
            memory=ours.Memory(
                stability=31.5,
                difficulty=6.2,
                last=now - 3 * DAY,
                due=now + 28.5 * DAY,
                reps=3,
                lapses=1,
                answers=[(now - 30 * DAY, 3, None), (now - 20 * DAY, 1, 10.0), (now - 3 * DAY, 3, 17.0)],
            ),
        ),
        ours.Note("two", "Algebra 3", "$$\\int_0^1 x\\,dx$$", "$\\frac12$", now - 2 * DAY),
        ours.Note(
            id="three",
            deck="Statistics",
            front="Overdue",
            back="yes",
            created=now - 60 * DAY,
            memory=ours.Memory(5.0, 5.0, now - 9 * DAY, now - 4 * DAY, 1, 0, [(now - 9 * DAY, 3, None)]),
        ),
    ]


def bring(col: Collection, notes: list[ours.Note], now: datetime, progress: bool) -> tuple[int, int]:
    """The package of `notes` imported into `col`: the notes new to it, and those brought up to date."""
    path = Path(tempfile.mkdtemp()) / "deck.apkg"
    with path.open("wb") as out:
        assert ours.package(out, notes, {"photo.png": PNG}.get, now) == 1
    options = ImportAnkiPackageOptions(with_scheduling=progress, with_deck_configs=False)
    log = col.import_anki_package(ImportAnkiPackageRequest(package_path=str(path), options=options)).log
    return len(log.new), len(log.updated)


def show(col: Collection) -> None:
    for cid in col.find_cards(""):
        c = col.get_card(cid)
        note, state = c.note(), c.memory_state
        when = f"back in {c.due - col.sched.today} days" if c.type == 2 else "new"
        memory = f"{state.stability:g} days, difficulty {state.difficulty:.1f}" if state else "no memory"
        answers = col.db.scalar("SELECT COUNT(*) FROM revlog WHERE cid = ?", cid)
        print(f"  {col.decks.name(c.did)}: {note.fields[0]!r} {note.tags}")
        print(f"      {when}, {memory}, {answers} answers")


def main() -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    for progress in (True, False):
        col = Collection(str(Path(tempfile.mkdtemp()) / "empty.anki2"))
        assert bring(col, deck(now, "A $\\lambda$ with $Av=\\lambda v$"), now, progress) == (3, 0)
        print(f"Anki {version}, its progress {'kept' if progress else 'left'}: 3 cards")
        show(col)
        assert [p.name for p in Path(col.media.dir()).iterdir()] == ["photo.png"]
        if progress:
            time.sleep(1.1)  # Anki takes a note again only if it is newer, to the second
            again = datetime.now(UTC)
            added, _updated = bring(col, deck(again, "Said another way"), again, progress)
            back = col.get_note(col.find_notes("tag:Forma_di_Jordan")[0]).fields[1]
            assert added == 0 and col.card_count() == 3 and back == "Said another way"
            print("  the same deck again: none added, the answer changed")
        col.close()


if __name__ == "__main__":
    main()
