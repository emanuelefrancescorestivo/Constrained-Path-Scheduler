"""What the game on the lectures finds in real ones (D327, AUDIT 253).

    python benchmarks/lecture_pieces.py [folder] [--signs | --drawings]

Downloads some forty public files of university courses, slides, notes, books' chapters and exercise sheets,
into `folder` (a temporary one otherwise; never into the repository: they are their authors'), cuts each
as the server does and prints what came of it: figures (D308), statements, slides, how many statements
were set again for a phone, and the seconds. A file already in the folder is not asked for again; one its
site no longer has is said and left out.

With `--signs`, instead, whether what is set again says what the page says (AUDIT 254): by another way than
the code's own, the page's letters are looked for in the pieces they went with, and must be in one each, and
be read in the page's order.

With `--drawings`, instead, what the app would draw for each file (D345): the drawings its own words speak of.
"""

from __future__ import annotations

import collections
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cps import drawings, figures, notefiles, statements

STANFORD = "https://web.stanford.edu/class/archive/cs/cs224n/cs224n.1246/slides"
FILES = {
    "slides": {
        "fleuret-1-1": "https://fleuret.org/dlc/materials/dlc-slides-1-1-from-anns-to-deep-learning.pdf",
        "fleuret-3-6": "https://fleuret.org/dlc/materials/dlc-slides-3-6-backprop.pdf",
        "fleuret-4-4": "https://fleuret.org/dlc/materials/dlc-slides-4-4-convolutions.pdf",
        "cs231n-2": "http://cs231n.stanford.edu/slides/2024/lecture_2.pdf",
        "cs231n-4": "http://cs231n.stanford.edu/slides/2024/lecture_4.pdf",
        "cs231n-5": "http://cs231n.stanford.edu/slides/2024/lecture_5.pdf",
        "cs224n-1": f"{STANFORD}/cs224n-spr2024-lecture01-wordvecs1.pdf",
        "cs224n-5": f"{STANFORD}/cs224n-spr2024-lecture05-rnnlm.pdf",
        "mit-6s191-1": "http://introtodeeplearning.com/slides/6S191_MIT_DeepLearning_L1.pdf",
        "mit-6s191-3": "http://introtodeeplearning.com/slides/6S191_MIT_DeepLearning_L3.pdf",
        "csc421-1": "https://www.cs.toronto.edu/~rgrosse/courses/csc421_2019/slides/lec01.pdf",
        "csc421-5": "https://www.cs.toronto.edu/~rgrosse/courses/csc421_2019/slides/lec05.pdf",
        "csc421-7": "https://www.cs.toronto.edu/~rgrosse/courses/csc421_2019/slides/lec07.pdf",
        "greedy": "https://www.cs.princeton.edu/~wayne/kleinberg-tardos/pdf/04GreedyAlgorithmsI.pdf",
        "flow": "https://www.cs.princeton.edu/~wayne/kleinberg-tardos/pdf/07NetworkFlowI.pdf",
        "uva-1": "https://uvadlc.github.io/lectures/nov2022/lecture1.pdf",
        "islr-2": "https://hastie.su.domains/ISLR2/Slides/Ch2_Statistical_Learning.pdf",
        "islr-8": "https://hastie.su.domains/ISLR2/Slides/Ch8_Tree_Based_Methods.pdf",
        "convex": "https://stanford.edu/~boyd/cvxbook/bv_cvxslides.pdf",
        "cs161-1": "https://stanford-cs161.github.io/winter2023/assets/files/lecture1-slides.pdf",
        "cs188-1": "https://inst.eecs.berkeley.edu/~cs188/sp24/assets/lectures/cs188-sp24-lec01.pdf",
        "cs50-0": "https://cdn.cs50.net/2023/fall/lectures/0/lecture0.pdf",
        "convexopt-1": "https://www.stat.cmu.edu/~ryantibs/convexopt/lectures/intro.pdf",
        "convexopt-5": "https://www.stat.cmu.edu/~ryantibs/convexopt/lectures/grad-descent.pdf",
        "cs230-1": "https://cs230.stanford.edu/files/C1M1.pdf",
        "cs230-3": "https://cs230.stanford.edu/files/C1M3.pdf",
        "cs324": "https://stanford-cs324.github.io/winter2022/assets/pdfs/Scaling%20laws%20pdf.pdf",
        "cmu-10701": "https://www.cs.cmu.edu/~epxing/Class/10701-10s/Lecture/lecture1.pdf",
    },
    "notes and books": {
        "cs229": "https://cs229.stanford.edu/notes2022fall/main_notes.pdf",
        "graphs": "https://jeffe.cs.illinois.edu/teaching/algorithms/book/05-graphs.pdf",
        "linear-algebra": "https://linear.axler.net/LADR4e.pdf",
        "matrices": "http://exo7.emath.fr/cours/ch_matrices.pdf",
        "taylor": "http://exo7.emath.fr/cours/ch_dl.pdf",
        "espaces": "http://exo7.emath.fr/cours/ch_ev.pdf",
        "suites": "http://exo7.emath.fr/cours/ch_suites.pdf",
        "algebre-1": "https://www.math.ens.psl.eu/~debarre/Algebre1.pdf",
        "algebre-2": "https://www.math.ens.psl.eu/~debarre/Algebre2.pdf",
        "integration": "https://www.imo.universite-paris-saclay.fr/~jean-francois.le-gall/IPPA2.pdf",
        "groups": "https://www.jmilne.org/math/CourseNotes/GT.pdf",
    },
    "exercise sheets": {
        "fiche-1": "http://exo7.emath.fr/ficpdf/fic00001.pdf",
        "fiche-13": "http://exo7.emath.fr/ficpdf/fic00013.pdf",
    },
}


def fetch(folder: Path, name: str, address: str) -> Path | None:
    there = folder / f"{name}.pdf"
    if not there.exists():
        try:
            asked = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(asked, timeout=60) as answer:
                there.write_bytes(answer.read())
        except OSError as error:
            print(f"{name}: not there any more ({error})")
            return None
    return there if b"%PDF-" in there.read_bytes()[:1024] else None


def signs(path: Path) -> tuple[int, list[str]]:
    """The statements of a file that can be set again, and those that lose a sign, show one twice or are
    read out of the page's order."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    book, tried, wrong = pdfium.PdfDocument(path.read_bytes()), 0, []
    for i in range(min(len(book), figures.PAGES_MOST)):
        page = book[i]
        lines = statements.rows(statements.signs(page, raw, figures._upright(page)))
        for said in statements.said(lines, i + 1, page.get_size(), []):
            new = statements.setting(said.lines)
            if new is None:
                continue
            tried += 1
            body, read, bad = statements.size(said.lines), [], False
            for s in (s for r in said.lines for s in r.signs if s.text != "\u00ad"):
                x, y = (s.box[0] + s.box[2]) / 2, (s.box[1] + s.box[3]) / 2
                there = [
                    k
                    for k, p in enumerate(new.pieces)
                    if p.box[0] - 0.1 <= x <= p.box[2] + 0.1 and p.box[1] - 0.1 <= y <= p.box[3] + 0.1
                ]
                word = s.style != "m" and s.text.isalpha() and s.size > 0.9 * body
                bad |= not there or (word and len(there) > 1)
                if there and word:
                    read.append(there[0])
            if bad or read != sorted(read):
                wrong.append(f"{path.stem} page {i + 1}")
    return tried, wrong


def told(path: Path) -> tuple[str, list[str], float]:
    """The drawings of what a file is about, and the milliseconds it took to tell, its text once read."""
    try:
        text = notefiles.text(path.name, path.read_bytes(), quick=True).text  # as the server reads it
    except notefiles.NotesError:
        return path.stem, [], 0.0
    start = time.perf_counter()
    found = drawings.about(text)
    return path.stem, found, 1000 * (time.perf_counter() - start)


def main() -> int:
    asked_for = [x for x in sys.argv[1:] if not x.startswith("--")]
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(asked_for[0] if asked_for else temporary)
        folder.mkdir(parents=True, exist_ok=True)
        named = [(name, at) for group in FILES.values() for name, at in group.items()]
        with ThreadPoolExecutor(8) as pool:
            got = dict(zip((n for n, _a in named), pool.map(lambda x: fetch(folder, *x), named), strict=True))
        if "--drawings" in sys.argv:
            with ProcessPoolExecutor(4) as many:
                rows = list(many.map(told, [there for there in got.values() if there is not None]))
            for name, found, _ms in rows:
                print(f"{name:16} {', '.join(drawings.SCENES[k].name for k in found) or '-'}")
            some, slowest = sum(bool(found) for _name, found, _ms in rows), max(ms for _n, _f, ms in rows)
            print(f"{some} of {len(rows)} files have drawings; the slowest told in {slowest:.0f} ms")
            return 0
        if "--signs" in sys.argv:
            with ProcessPoolExecutor(4) as many:
                all_of = list(many.map(signs, [there for there in got.values() if there is not None]))
            wrong = [where for _n, some in all_of for where in some]
            print(
                f"{sum(n for n, _some in all_of)} statements can be set again, {len(wrong)} not right:", wrong
            )
            return 0
        print(f"{'':18}{'figures':>9}{'said':>6}{'for a phone':>13}{'slides':>8}{'seconds':>9}")
        for group, files in FILES.items():
            tried = drawn = asked = said = phone = 0
            for name in files:
                there = got[name]
                if there is None:
                    continue
                start = time.perf_counter()
                found = figures.cut(there.read_bytes())
                took = time.perf_counter() - start
                tried += 1
                if found is None:
                    print(f"{name:18} could not be cut")
                    continue
                kinds = collections.Counter(f.kind for f in found)
                again = sum(f.kind == "said" and f.width == figures.SET_WIDE for f in found)
                drawn += bool(kinds["figure"])
                asked += bool(found)
                said += kinds["said"]
                phone += again
                print(f"{name:18}{kinds['figure']:9}{kinds['said']:6}{again:13}{kinds['slide']:8}{took:9.1f}")
            print(f"{group}: {tried} files, {drawn} with figures, {asked} with something to ask;", end=" ")
            print(f"{said} statements, {phone} of them set again for a phone\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
