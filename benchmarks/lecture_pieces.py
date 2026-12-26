"""What the game on the lectures finds in real ones (D327, AUDIT 253).

    python benchmarks/lecture_pieces.py [folder] [--signs | --sheet=page.html | --drawings | --facts [--show] | --read]
        [--others]

Downloads some forty public files of university courses, slides, notes, books' chapters and exercise sheets,
into `folder` (a temporary one otherwise; never into the repository: they are their authors'), cuts each
as the server does and prints what came of it: figures (D308), statements, slides, how many statements
were set again for a phone, and the seconds. A file already in the folder is not asked for again; one its
site no longer has is said and left out.

With `--signs`, instead, whether what is set again says what the page says (AUDIT 254): by another way than
the code's own, the page's letters are looked for in the pieces they went with, and must be in one each, and
be read in the page's order.

With `--sheet=page.html`, instead, every figure that has a name, laid out under it on one page, to be judged by
eye: the game asks which figure that name is of, so the figure has to show it (AUDIT 293).

With `--drawings`, instead, what the app would draw for each file (D345): the drawings its own words speak of.

With `--facts`, instead, what the rules read in each file with no model (D346): what a word means, the year of a
thing, what is under a title; and how many files alone give Pictures a round, the one game that asks from them
since D360. With `--show`, each of them, to be judged by eye: the rules were written on these files, so on
others expect less.

With `--read`, instead, how much of each file the model that writes the games' questions is given (D360): all of
it, a part at a time; how much it was before, the first pages a plan keeps (AUDIT 306); and what a call for each
part costs. At most: two characters a token and the answer's whole cap. About: three characters a token (between
the two and four `syllabus_cost.py` assumes) and an answer of `ANSWER` characters, the size of a whole one written
by hand. No answer of the model's was measured.

With `--others`, all of it on some sixty lectures of other subjects than mathematics and computing, from law to
neuroscience, in English, French, Italian and Spanish: with `--drawings`, those that get one of ours (AUDIT 287).
"""

from __future__ import annotations

import base64
import collections
import html
import statistics
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cps import ai, drawings, facts, figures, notefiles, questions, service, statements, studyplan

ANSWER = 9_200  # characters of ten questions, ten sentences, eight pairs and eight gaps, written by hand once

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

OCW = "https://ocw.mit.edu/courses"
# Lectures of seventeen subjects that are not ours, in four languages (AUDIT 287, D346).
OTHERS = {
    "en-biology-1": f"{OCW}/7-013-introductory-biology-spring-2013/0d82fc0e2344d6e0f5c3c44314c413ec_BK1afo-GMag.pdf",
    "en-biology-2": f"{OCW}/7-013-introductory-biology-spring-2013/82ae7ccacc898ba8cc2d8d3ad4081fd2_dKLkXQEN9XU.pdf",
    "en-biology-3": f"{OCW}/7-013-introductory-biology-spring-2013/4aeda08132855ce681cbb60c0b4f11cc_b_lgH_ZnCmg.pdf",
    "en-chemistry-1": f"{OCW}/5-111sc-principles-of-chemical-science-fall-2014/17f6f94e131363b64896634f206b4d02_YkYeYhXUeEE.pdf",
    "en-chemistry-2": f"{OCW}/5-111sc-principles-of-chemical-science-fall-2014/b7a673a31ef01ff0eecfd9e20b849a36_Qg7pQ_CYaIQ.pdf",
    "en-chemistry-3": f"{OCW}/5-111sc-principles-of-chemical-science-fall-2014/7feeca142ed80e5aa65794a41ce4b0ce_-jJz5OMmuP0.pdf",
    "en-energy-1": f"{OCW}/22-081j-introduction-to-sustainable-energy-fall-2010/dbd59023c32a16e255cf1f12e3889647_MIT22_081JF10_midterm1_sol.pdf",
    "en-energy-2": f"{OCW}/22-081j-introduction-to-sustainable-energy-fall-2010/9b4ffa8784b1d7d5229f48d352a2abb6_MIT22_081JF10_midterm1.pdf",
    "en-energy-3": f"{OCW}/22-081j-introduction-to-sustainable-energy-fall-2010/ff50ecb2db48f84755b97c270f386dd0_MIT22_081JF10_lec01a_2.pdf",
    "en-finance-1": f"{OCW}/15-401-finance-theory-i-fall-2008/96e6c52361da43630f9f2e7c52e4a7c1_P03PfYgNjmw.pdf",
    "en-finance-2": f"{OCW}/15-401-finance-theory-i-fall-2008/27d78b80970cff3939a71f7db09de86a_JE80wLNIhjE.pdf",
    "en-finance-3": f"{OCW}/15-401-finance-theory-i-fall-2008/bfb2918cabc110ae7dd1eaff2e744d0f_i_pLF9J3QPE.pdf",
    "en-genetics-1": f"{OCW}/7-03-genetics-fall-2004/ed85e9623238e779d5b3826ea1a7cb90_lecture1.pdf",
    "en-genetics-2": f"{OCW}/7-03-genetics-fall-2004/ff8e66f0e447d836b399030c1cd5161e_lecture4.pdf",
    "en-genetics-3": f"{OCW}/7-03-genetics-fall-2004/582691e6cdd52354d8e420c583802265_lecture7.pdf",
    "en-history-medieval-1": f"{OCW}/21h-132-the-ancient-world-rome-spring-2017/bbd6e7ec5a759c1f81d761f7c52b4857_MIT21H_132S17_Introduction.pdf",
    "en-history-medieval-2": f"{OCW}/21h-132-the-ancient-world-rome-spring-2017/ea34bca3ad5924b20dc9fa949d1b4864_MIT21H_132S17_2PunicWarHan.pdf",
    "en-history-medieval-3": f"{OCW}/21h-132-the-ancient-world-rome-spring-2017/a934ee6a5828ca47d849bdf0956d2329_MIT21H_132S17_CivilWar.pdf",
    "en-history-us-1": f"{OCW}/21h-101-american-history-to-1865-fall-2010/78226afa33a4275464109306eaec2510_MIT21H_101F10_dane_tree.pdf",
    "en-law-1": "https://www.bolton.ac.uk/assets/Contract-Law-Introductory-Lecture-v2.pdf",
    "en-linguistics-1": f"{OCW}/24-900-introduction-to-linguistics-spring-2022/mit24_900s22_lec1.pdf",
    "en-linguistics-2": f"{OCW}/24-900-introduction-to-linguistics-spring-2022/mit24_900s22_lec4.pdf",
    "en-linguistics-3": f"{OCW}/24-900-introduction-to-linguistics-spring-2022/mit24_900s22_lec7.pdf",
    "en-macro-1": f"{OCW}/14-02-principles-of-macroeconomics-spring-2023/1zBfWYDTb6TlxnUezDwGOJ1I9mpt6z6y7_transcript.pdf",
    "en-macro-2": f"{OCW}/14-02-principles-of-macroeconomics-spring-2023/1sWJWc4iYESuo4fu0vAqT8aS-KuSosPpq_transcript.pdf",
    "en-macro-3": f"{OCW}/14-02-principles-of-macroeconomics-spring-2023/1D2J0hZ4OOK_64efyerSmZjyoO5QN56sd_transcript.pdf",
    "en-neuro-1": f"{OCW}/9-01-introduction-to-neuroscience-fall-2007/918a3e33ec709072082f742bdbac8c44_09_vision1.pdf",
    "en-neuro-2": f"{OCW}/9-01-introduction-to-neuroscience-fall-2007/789180c4f020757dcec75bdab822f590_12_hearing.pdf",
    "en-neuro-3": f"{OCW}/9-01-introduction-to-neuroscience-fall-2007/b81b265b817be0fecfb6d534bbe55588_15_motor2.pdf",
    "en-philosophy-1": "https://spot.colorado.edu/~tooley/Introductory%20Lecture%201.pdf",
    "en-philosophy-2": "https://users.manchester.edu/Facstaff/SSNaragon/Online/texts/201/SocratesPlato.pdf",
    "en-physics-em-1": f"{OCW}/8-02-physics-ii-electricity-and-magnetism-spring-2007/8_02_s_07_coursetextbook.pdf",
    "en-physics-em-2": f"{OCW}/8-02-physics-ii-electricity-and-magnetism-spring-2007/ic_w01d2_2.pdf",
    "en-physics-em-3": f"{OCW}/8-02-physics-ii-electricity-and-magnetism-spring-2007/prs_w01d2_qonly.pdf",
    "en-psychology-1": f"{OCW}/9-00sc-introduction-to-psychology-fall-2011/mit9_00sc_f11_coursetextbook.pdf",
    "en-psychology-2": f"{OCW}/9-00sc-introduction-to-psychology-fall-2011/9c6b7cba180bc5d5187e9ca4e16052e5_SFPPw6sDHEI.pdf",
    "en-psychology-3": f"{OCW}/9-00sc-introduction-to-psychology-fall-2011/9e47aef9b886932fadaa13a0487d8b4c_QvK6YdFKMY8.pdf",
    "en-urban-1": f"{OCW}/11-001j-introduction-to-urban-design-and-development-spring-2006/imageatt.pdf",
    "en-urban-2": f"{OCW}/11-001j-introduction-to-urban-design-and-development-spring-2006/11_001_Lecture_5.pdf",
    "en-urban-3": f"{OCW}/11-001j-introduction-to-urban-design-and-development-spring-2006/8_bzoning.pdf",
    "es-biology-2": "https://mmegias.webs2.uvigo.es/descargas/atlas-celula-08-ciclo-celular.pdf",
    "es-biology-4": "https://embriologia.facmed.unam.mx/wp-content/uploads/2019/07/Fundamentosdeciclocelular.pdf",
    "es-economics-1": "https://campusvirtual.ull.es/ocw/pluginfile.php/5821/mod_resource/content/0/Presentacion_de_Terma_1_OCW_Economia_2013.pdf",
    "es-economics-7": "https://ocw.uniovi.es/mod/resource/view.php?id=4630",
    "fr-biology-4": "https://www.univ-tiaret.dz/files/2404/240418-6621303f5b39e/Le%20cycle%20cellulaire.pdf",
    "fr-biology-5": "https://elearning.univ-bejaia.dz/mod/resource/view.php?id=367454",
    "fr-biology-6": "https://elearning.univ-bejaia.dz/mod/resource/view.php?id=435916",
    "fr-law-1": "https://idai.pantheonsorbonne.fr/sites/default/files/inline-files/Droit%20constitutionnel%20-%20TD%201%20introduction_compressed.pdf",
    "fr-marketing-2": "https://elearning.univ-bejaia.dz/mod/resource/view.php?id=389227",
    "fr-marketing-3": "https://elearning.univ-bejaia.dz/mod/resource/view.php?id=389252",
    "fr-marketing-4": "https://moodle.luniversitenumerique.fr/mod/resource/view.php?id=14230",
    "fr-marketing-5": "https://zenodo.org/record/572381/files/fasicule%20td%20marketing.pdf",
    "fr-sociology-1": "https://ummto.dz/fsecsg/wp-content/uploads/2020/10/Cours-final-Intro-a-la-sociologie-Dettes.pdf",
    "fr-sociology-2": "https://www.melchior.fr/sites/melchior/files/cours/synthese/Cours%201%20Objet%20et%20m%C3%A9thode%20de%20la%20sociologie.pdf",
    "fr-sociology-3": "https://youcefmohmed.github.io/Aminagement-du-territoire/S4/Sociologie/Cours_1_Sociologie_R_17.pdf",
    "fr-sociology-4": "https://elearning.univ-bejaia.dz/mod/resource/view.php?id=172887",
    "it-business-2": "https://www.economia.unicampania.it/images/didattica/FIT/lezioni_19-20/1_Economia_Aziendale_Estratto.pdf",
    "it-business-3": "https://moodle2.units.it/pluginfile.php/389484/mod_resource/content/1/AZIENDA%20INTRO.pdf",
    "it-history-1": "https://scienzepolitiche.uniroma2.it/wp-content/uploads/2023/10/Lezione-24-ottobre-prima-guerra-mondiale.pdf",
    "it-history-2": "https://giurisprudenza.i-learn.unito.it/pluginfile.php/438416/mod_resource/content/8/Prima%20guerra%20mondiale%20e%20dopoguerra.pdf",
    "it-history-3": "https://moodle2.units.it/pluginfile.php/463252/mod_resource/content/1/Slides%20del%20corso%202021-2022.pdf",
    "it-history-4": "https://scienzepolitiche.uniroma2.it/wp-content/uploads/2023/10/Prima-guerra-mondiale.pdf",
    "it-history-6": "https://moodle2.units.it/pluginfile.php/813794/mod_resource/content/1/Lezione_1.pdf",
    "it-law-5": "https://stem.elearning.unipd.it/mod/resource/view.php?id=287646",
}  # fmt: skip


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


def shown(path: Path) -> tuple[str, list[figures.Figure]]:
    """The figures of a file, statements and slides left out."""
    return path.stem, [f for f in figures.cut(path.read_bytes()) or [] if f.kind == "figure"]


def words(path: Path) -> str:
    """A file's text as the server reads it, before it keeps the first pages (`studyplan.TEXT_PER_FILE`)."""
    try:
        return notefiles.text(path.name, path.read_bytes(), quick=True).text
    except notefiles.NotesError:
        return ""


def tells(path: Path) -> tuple[str, list[facts.Fact], float, bool]:
    """What the rules read in a file, the milliseconds it took to tell, its text once read, and whether it
    gives Pictures a round by itself."""
    text = words(path)
    start = time.perf_counter()
    found = facts.read(text)
    took = 1000 * (time.perf_counter() - start)
    count = collections.Counter(f.kind for f in found) + collections.Counter(
        event=sum(bool(f.event) for f in found)
    )
    return path.stem, found, took, service._enough_drawn(count)


def reads(path: Path) -> tuple[str, int, int, float, float]:
    """A file's characters, the calls that read all of it, and what they cost at most and about."""
    text = words(path)
    parts = questions.parts(text)
    system = len(questions.prompt("", "English", "", "")[0])
    most = [ai.cost(ai.CLASS_MODEL, round((system + len(p)) / 2), questions.MAX_TOKENS) for p in parts]
    about = [ai.cost(ai.CLASS_MODEL, round((system + len(p)) / 3), round(ANSWER / 3)) for p in parts]
    return path.stem, len(text), len(parts), sum(most), sum(about)


def told(path: Path) -> tuple[str, list[str], float]:
    """The drawings of what a file is about, and the milliseconds it took to tell, its text once read."""
    text = words(path)[: studyplan.TEXT_PER_FILE]
    start = time.perf_counter()
    found = drawings.about(text)
    return path.stem, found, 1000 * (time.perf_counter() - start)


def main() -> int:
    asked_for = [x for x in sys.argv[1:] if not x.startswith("--")]
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(asked_for[0] if asked_for else temporary)
        folder.mkdir(parents=True, exist_ok=True)
        groups = {"other subjects": OTHERS} if "--others" in sys.argv else FILES
        named = [(name, at) for group in groups.values() for name, at in group.items()]
        with ThreadPoolExecutor(8) as pool:
            got = dict(zip((n for n, _a in named), pool.map(lambda x: fetch(folder, *x), named), strict=True))
        if "--facts" in sys.argv:
            with ProcessPoolExecutor(4) as many:
                read = list(many.map(tells, [there for there in got.values() if there is not None]))
            for name, found, _ms, _first in read:
                kinds = collections.Counter(f.kind for f in found)
                print(f"{name:24}" + "".join(f"{kinds[k]:4} {k}s" for k in facts.KINDS))
                for f in found if "--show" in sys.argv else ():
                    print(f"      {f.key} => {'; '.join(f.said)}")
            every = collections.Counter(f.kind for r in read for f in r[1])
            print(", ".join(f"{every[k]} {k}s" for k in facts.KINDS), f"in {len(read)} files;", end=" ")
            print(f"{sum(bool(r[1]) for r in read)} say one or more,", end=" ")
            print(f"{sum(r[3] for r in read)} give Pictures a round alone;", end=" ")
            print(f"the slowest read in {max(r[2] for r in read):.0f} ms")
            return 0
        if "--read" in sys.argv:
            with ProcessPoolExecutor(4) as many:
                sizes = dict(
                    (r[0], r[1:]) for r in many.map(reads, [there for there in got.values() if there])
                )
            before = studyplan.TEXT_PER_FILE
            for group, files in groups.items():
                of = {name: sizes[name] for name in files if name in sizes and sizes[name][1]}
                for name, (chars, calls, most, about) in of.items():
                    share = min(1.0, before / chars)
                    print(f"{name:24}{chars:9,} characters, {share:4.0%} of them read before;", end=" ")
                    print(
                        f"{calls} call{'s' if calls > 1 else ' '} at most {most:.2f} $, about {about:.2f} $"
                    )
                long = sum(chars > before for chars, *_rest in of.values())
                lost = 1 - sum(min(c, before) for c, *_rest in of.values()) / sum(
                    c for c, *_rest in of.values()
                )
                print(
                    f"{group}: {len(of)} files with enough to ask about, {long} longer than what was read before,",
                    end=" ",
                )
                print(f"{lost:.0%} of all their text not read; the middle one", end=" ")
                print(f"{statistics.median(c for c, *_rest in of.values()):,.0f} characters;", end=" ")
                calls = sum(n for _c, n, *_rest in of.values())
                print(
                    f"{calls} calls, each at most {sum(m for *_r, m, _a in of.values()) / calls:.2f} $",
                    end=" ",
                )
                print(f"and about {sum(a for *_r, a in of.values()) / calls:.2f} $\n")
            return 0
        if sheet := next((x.partition("=")[2] for x in sys.argv if x.startswith("--sheet=")), ""):
            with ProcessPoolExecutor(4) as many:
                cut = list(many.map(shown, [there for there in got.values() if there is not None]))
            cards = [
                f"<figure><img src='data:image/png;base64,{base64.b64encode(f.png).decode()}'><figcaption>"
                f"<b>{html.escape(f.caption)}</b> {name}, page {f.page}</figcaption></figure>"
                for name, some in cut
                for f in some
                if f.caption
            ]
            Path(sheet).write_text(
                "<!doctype html><meta charset=utf-8><title>Named figures</title><style>body{display:grid;"
                "grid-template-columns:repeat(auto-fill,170px);gap:6px;font:11px sans-serif;background:#888}"
                "figure{margin:0;padding:4px;background:#fff}img{width:100%;height:110px;object-fit:contain}"
                f"</style>{''.join(cards)}",
                encoding="utf-8",
            )
            every = sum(len(some) for _name, some in cut)
            print(
                f"{every} figures in {sum(bool(some) for _name, some in cut)} of {len(cut)} files;", end=" "
            )
            print(f"{len(cards)} have a name, laid out in {sheet}")
            return 0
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
        for group, files in groups.items():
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
