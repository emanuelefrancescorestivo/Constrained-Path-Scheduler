"""
D346 (the owner: "a dynamic, flexible pipeline that can do the same for no matter which student of which
university"): what a lecture says that a game can ask, read by rules from its text, whatever the subject and
in the four languages; and the texts they are read from: a PDF whose accents stand apart (AUDIT 288), a page
or a book written on Moodle itself. What the games make of them is in `test_facts_games`.

The lectures here are made up, on the shapes met in public ones (`benchmarks/lecture_pieces.py --facts`).
"""

from __future__ import annotations

import time

import pytest

from cps import facts, notefiles, pdftext, studyplan

HISTORY = """La Prima guerra mondiale

Cronologia
• 28 giugno 1914: attentato di Sarajevo
• 26 aprile 1915: Patto di Londra
• 24 ottobre 1917: disfatta di Caporetto
• 28 giugno 1919: Trattato di Versailles
• Triplice Alleanza (1882): Germania, Austria, Italia

Il fronte interno
• Mobilitazione industriale
• Lavoro delle donne nelle fabbriche
• Censura e propaganda

Nel 1917 gli Stati Uniti entrano in guerra a fianco dell'Intesa.
Ricevimento: mercoledì alle 15, studio 4.
"""
BIOLOGY = """# Cell death
- Necrosis: death of a cell by injury, its membrane broken
- Apoptosis: programmed death of a cell, without inflammation
- Autophagy: digestion of a cell's own parts in its lysosomes
- Pyroptosis – death of an infected cell that calls the immune system
# Basal ganglia
- striatum
- globus pallidus
- substantia nigra
- subthalamic nucleus
"""


def _of(kind: str, text: str) -> dict[str, tuple[str, ...]]:
    return {f.key: f.said for f in facts.read(text) if f.kind == kind}


# -- what a word means --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "term", "said"),
    [
        ("• Apoptosis: programmed death of a cell, without inflammation", "Apoptosis", "Programmed death of"),
        ("Un contrat est un accord de volontés qui crée des obligations.", "Contrat", "Accord de volontés"),
        ("- Dolo: raggiro che induce l'altra parte a concludere il contratto", "Dolo", "Raggiro che"),
        ("El trueque es un intercambio de un bien por otro bien.", "Trueque", "Intercambio de un bien"),
        ("3.2. Moratorium: a delay in payment agreed with the creditors", "Moratorium", "A delay in payment"),
        (
            "Principle of subsidiarity: the Union acts only where States cannot",
            "Principle of subsidiarity",
            "The",
        ),
        # Words that near their singular look like a course's own in another language: "classe", "contrôle".
        ("Control group: the subjects who are not given the treatment", "Control group", "The subjects who"),
        (
            "Class struggle: the conflict between those who own and those who work",
            "Class struggle",
            "The conf",
        ),
        ("Test crossTest crossTest cross: a cross with a homozygote recessive", "Test cross", "A cross with"),
        ("◆ I sofisti: maestri di retorica che insegnano a pagamento", "I sofisti", "Maestri di retorica"),
        (
            "L’initiateur : celui qui suggère le premier l’achat\uf0e8\uf0e8",
            "L’initiateur",
            "suggère le premier l’achat",
        ),
    ],
)
def test_a_term_and_what_it_is_in_the_four_languages(line, term, said):
    [(key, (answer,))] = _of("term", line).items()
    assert key == term and said.casefold() in answer.casefold() and not answer.endswith(".")
    assert facts.read(line)[0].id == facts.read(line)[0].id  # a name to remember it by


NOTHING = [
    # A label, not a term: it names nothing without the page it stands on.
    "Consequences: the civilians become targets of the war",
    "Conseguenze principali: i civili diventano obiettivi di guerra",
    "Exemple : un vendeur cache le défaut de la chose vendue",
    "Special case: a function of one variable with a maximum",
    # Somebody speaking, or a sentence that leans on the one before.
    "So this is a conversion factor that you will use again and again.",
    "And there is a combinatorial code of gene expression for each cell type.",
    "Questo è un principio che la Corte ha poi abbandonato.",
    # What a lecture says of itself.
    "Professor: the one who teaches the course on Mondays",
    "Office hours: Wednesday from three to five in the afternoon",
    "Contact: the secretary of the department, second floor",
    "Assignment 3: read the chapter on the law of contract",
    "Little test: same format as the quizzes, one sheet of notes allowed",
    "Plan du cours : le contrat, la responsabilité, les biens",
    "Auditors: welcome, please come to the lectures as well",
    "Travail à faire : à l'aide du texte ci-dessus, vous allez analyser un marché",
    "Therefore, another aim: tools to read new papers alone",
    "Detour: scaling laws for learning without parameters",
    "Listed below: the ten favourite results of the author",
    "N'oubliez pas : on fait la même chose à droite et à gauche",
    "Disclaimer: another class may suit you better than this one does",
    "Orange line: the fit of a linear regression to the points",
    "Backpropagation: a simple example",
    "III: les grands courants de la sociologie",
    # A book, a picture's source, a line of the contents.
    "D. Gershgorn. The data that transformed research, July 2017",
    "[3] Cutler, B. L., & Wells, G. L. (2009). Expert testimony on eyewitnesses",
    "Mini manuel de biologie : cours et exercices. J M Petit, S Arico, R Julien",
    "Baltimore, MD: Lippincott Williams & Wilkins, 2007",
    "Optimal margin classifiers: the dual form (optional reading) . . . 69",
    "Transcription : chez les eucaryotes 45",
    "Smith, John. The history of law, 2nd ed. London: Penguin, 1998",
    "Figure by the author, after Rossi et al., Neurons, 2nd ed.",
    "P. AVRIL et J. GICQUEL, Lexique de droit constitutionnel, P.U.F., 2016",
    # Cut short by the page, or a formula out of its page.
    "Prophase: the chromosomes condense and the envelope of the",
    "Saddle point: a point where",
    "Gradient: the vector ∇f(x) of the partial derivatives of f",
    "Extension : SoitK un corps et soit une extension deK dans un autre corps",
    "Working capital: the change-- is money for the business to grow",
    # The answer would name what is asked.
    "Industrial revolution: the revolution of industrial production",
]


@pytest.mark.parametrize("line", NOTHING)
def test_what_says_nothing_alone_is_no_fact(line):
    assert facts.read(line) == [] and facts.read(f"A title\n• {line}\n\nAnother page.") == []


# -- when -------------------------------------------------------------------------------------------------


def test_the_year_of_a_thing_is_hidden_and_its_event_has_a_name():
    found = [f for f in facts.read(HISTORY) if f.kind == "year"]
    said = {f.key: (f.said[0], f.event) for f in found}
    assert said["28 giugno […]: attentato di Sarajevo"] == ("1914", "Attentato di Sarajevo")
    assert said["Triplice Alleanza ([…]): Germania, Austria, Italia"] == ("1882", "Triplice Alleanza")
    assert said["Nel […] gli Stati Uniti entrano in guerra a fianco dell'Intesa."][0] == "1917"
    assert len(found) == 6 and all("19" not in f.key and "18" not in f.key for f in found)


@pytest.mark.parametrize(
    ("line", "year", "event"),
    [
        ("In 1953, Watson and Crick deduced the double helix of DNA.", "1953", None),
        ("1789 : prise de la Bastille", "1789", "Prise de la Bastille"),
        ("Le traité de Rome (1957)", "1957", "Le traité de Rome"),
        ("La Constitución de Cádiz (1812): una Nación soberana", "1812", "La Constitución de Cádiz"),
        ("August 1918: battle of Amiens (tanks, aircraft and infantry used together, a new kind of war)",
         "1918", "Battle of Amiens"),
        ("Entrata in vigore il 1° gennaio 1948", "1948", None),
    ],
)  # fmt: skip
def test_a_year_is_found_as_each_language_writes_it(line, year, event):
    [f] = [f for f in facts.read(line) if f.kind == "year"]
    assert f.said == (year,) and facts.GAP in f.key and year not in f.key
    assert event is None or f.event == event


@pytest.mark.parametrize(
    "line",
    [
        "Scotopic vision is 1000 x more sensitive to light than photopic vision",  # so many times
        "Welcome to 1402, an introduction to macroeconomics for everybody.",  # a course's number
        "The nerve has about 1500 fibres in the cat and 3000 in the dog",  # two numbers, cells
        "From 1914 to 1918 the front moved by a few kilometres",  # two dates
        "Sessione estiva: 22 maggio, 23 giugno, 14 luglio 2026",  # an exam's
        "Reigned 1643-1715 over France and Navarre",  # a stretch of time
        "1970—90: approaches based on knowledge written by experts",
        "1960s: early interior-point methods for linear programming",
        "Did my PhD in Computer Science at Brown (2023)",  # the teacher's
        "But a sharp drop in the average age began in 1940",  # it leans on what was said before
        "2017—: ever larger models of language",  # and on
        "© 2003 Ancient World Mapping Center, all the maps of the course",
        "The population was 1960: 3 billion, a quarter in the West",
    ],
)
def test_a_number_that_is_no_year_or_no_date_of_the_subject(line):
    assert _of("year", line) == {}


# -- what stands under a title --------------------------------------------------------------------------


def test_a_title_has_the_points_under_it():
    assert _of("group", BIOLOGY)["Basal ganglia"][0] == "striatum" and len(_of("group", BIOLOGY)) == 2
    assert _of("group", HISTORY)["Il fronte interno"][2] == "Censura e propaganda"


def test_an_italian_article_is_nobody_speaking_and_a_sign_of_a_font_is_a_bullet():
    slide = "I trattati di pace\n\uf0fc Versailles\n\uf0fc Saint-Germain\n\uf0fc Sèvres\n"
    assert _of("group", slide) == {"I trattati di pace": ("Versailles", "Saint-Germain", "Sèvres")}
    assert _of("group", slide.replace("I trattati di pace", "I think that")) == {}


def test_a_title_in_the_middle_of_a_page_is_nobodys():
    """Some slides are read with the points first and their title after: the points under "Anaphase" would be
    the next phase's."""
    page = "- The nuclei form again\n- The envelope closes\n- The nucleolus appears\n2.5. Telophase\n"
    before = "- The chromatids part\n- They move to the poles\n- The cell grows longer\n2.4. Anaphase\n"
    assert _of("group", before + page) == {}
    top = "2.5. Telophase\n- The nuclei form again\n- The envelope closes\n- The nucleolus appears"
    assert list(_of("group", "Mitosis, the whole of it.\n\n" + top)) == ["Telophase"]


def test_a_page_s_running_head_is_no_title_and_an_item_of_two_titles_no_answer():
    pages = "\n\n".join(
        f"Cell biology, first year\n{title}\n- {a}\n- {b}\n- {c}\n- Next time"
        for title, a, b, c in (
            ("Membranes", "a double layer of lipids", "channels", "receptors"),
            ("Ribosomes", "two subunits", "messenger read", "proteins made"),
            ("Mitochondria", "two membranes", "their own genome", "energy of the cell"),
        )
    )
    found = _of("group", pages)
    assert set(found) == {"Membranes", "Ribosomes", "Mitochondria"}
    assert all("Next time" not in points for points in found.values())


def test_the_answers_to_choose_from_are_no_points():
    """A question of a slide, whose four answers are no truths."""
    said = (
        "a force and no torque",
        "no force and a torque",
        "a force and a torque",
        "no force and no torque",
    )
    assert facts.read("The dipole will feel\n" + "\n".join(f"{k}. {x}" for k, x in enumerate(said, 1))) == []


def test_a_plane_is_no_plan_and_a_cone_no_account():
    slide = "Projections\n- the least squares line\n- distance from a plane\n- cones of light"
    assert _of("group", slide)["Projections"][1:] == ("distance from a plane", "cones of light")
    assert _of("group", slide.replace("Projections", "Plan")) == {}


# -- kept, and fast ----------------------------------------------------------------------------------------


def test_facts_are_kept_as_plain_lists_and_read_back():
    found = facts.read(HISTORY + "\n" + BIOLOGY)
    assert {f.kind for f in found} == set(facts.KINDS) and facts.unpack(facts.pack(found)) == found
    assert len({f.id for f in found}) == len(found)


def test_what_older_rules_found_on_pages_not_kept_is_read_once_more():
    later = facts.read(HISTORY + "\n" + BIOLOGY)
    wrong = facts.Fact("term", "Consequences", ("The civilians become targets of the war",))  # refused since
    assert facts.again([*later, wrong], "The first pages, which speak of something else.") == later
    first = facts.again(later, HISTORY)
    assert first == facts.read(BIOLOGY)  # what is in the pages kept was read there, or refused there


def test_a_file_gives_a_few_facts_of_each_kind_from_all_of_it():
    names = ["".join(chr(97 + int(d)) for d in str(k)) for k in range(300)]
    long = "\n\n".join(f"In {1200 + k} the abbey of Saint {x} was founded." for k, x in enumerate(names))
    found = facts.read(long)
    assert len(found) == facts.MOST and found[0].said == ("1200",) and int(found[-1].said[0]) > 1450
    start = time.perf_counter()
    facts.read((HISTORY + BIOLOGY) * 12)
    assert time.perf_counter() - start < 2  # some fifteen thousandths here; a server at work may be slower


def test_words_a_font_has_broken_are_not_asked():
    good = "Escasez: los recursos no bastan para todas las necesidades"
    bad = "Mercado: un mecanismo en el que compradores y vendedores acuerdan la canZdad de los bienes"
    others = " suscepZble alternaZva saZsfacer uZlizar producOvo "
    assert set(_of("term", f"{good}\n{bad}\n{others}")) == {"Escasez"}
    names = "ImageNet: a set of labelled pictures, a million and more of them"  # a name, not a break
    assert set(_of("term", names)) == {"ImageNet"}


# -- the texts they are read from -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("apart", "whole"),
    [
        ("c´ elula, funci´ on, a˜ no", "célula, función, año"),
        ("la th´ eorie de Fran¸ cois : ann´ ee, ˆ etre", "la théorie de François : année, être"),
        ("perch` e, citt` a e cos`ı", "perchè, città e così"),
    ],
)  # fmt: skip
def test_accents_set_apart_go_back_on_their_letters(apart, whole):
    """AUDIT 288."""
    assert pdftext.accented(apart) == whole


@pytest.mark.parametrize(
    "text",
    [
        "l´uomo e l´ambiente, un´altra volta, dell´azienda",  # an accent typed for an apostrophe
        "ˆf(x) and ˆβ, the estimators; the `print` of a list",
        "un seul mot : ann´ ee",  # one is not a font's habit
    ],
)
def test_an_apostrophe_or_a_formula_s_hat_is_left_alone(text):
    assert pdftext.accented(text) == text


def test_a_line_that_ends_with_a_preposition_goes_on_below():
    assert notefiles._joined("Il Patto di\nLondra") == "Il Patto di Londra"
    assert notefiles._joined("Introduction à la\nSociologie") == "Introduction à la Sociologie"
    assert notefiles._joined("f(x) = e\nProposition 2") == "f(x) = e\nProposition 2"  # a number, no word


PAGE = """<h3>Les vices du consentement</h3>
<p>Le <strong>consentement</strong> doit &ecirc;tre libre.</p>
<table><tr><th>Terme</th><th>Sens</th></tr>
<tr><td><p>Dol</p></td>
<td><p>man&oelig;uvre destin&eacute;e &agrave; tromper l'autre partie</p></td></tr></table>
<ul><li>Erreur</li><li>Dol</li><li>Violence</li></ul><script>track()</script><nav>Accueil</nav>"""


def test_a_page_written_on_moodle_is_read_as_notes_are():
    read = notefiles.text("Chapitre 2.html", PAGE.encode(), quick=True)
    assert read.kind == "html" and "### Les vices du consentement" in read.text
    assert "Le **consentement** doit être libre." in read.text and "- Erreur\n- Dol\n- Violence" in read.text
    assert "track" not in read.text and "Accueil" not in read.text and "<" not in read.text
    assert _of("term", read.text)["Dol"] == ("Manœuvre destinée à tromper l'autre partie",)


SITE = "https://moodle.example.org"


def _module(kind: str, name: str, contents: list[dict], number: int = 7) -> dict:
    return {
        "id": number,
        "name": name,
        "modname": kind,
        "url": f"{SITE}/mod/{kind}/view.php?id={number}",
        "contents": contents,
    }


def _written(path: str, title: str = "") -> dict:
    """A page or a chapter as Moodle sends it: no size, its title in `content`."""
    return {
        "type": "file",
        "filename": "index.html",
        "filepath": f"/{path}",
        "filesize": 0,
        "fileurl": f"{SITE}/webservice/pluginfile.php/9/mod/{path}index.html?forcedownload=1",
        "content": title,
        "timemodified": 1_790_000_000,
    }


def test_the_pages_and_the_books_of_a_course_are_read_too():
    photo = {
        "type": "file",
        "filename": "map.png",
        "filesize": 9,
        "fileurl": f"{SITE}/webservice/pluginfile.php/9/x.png",
    }
    contents = [
        {
            "section": 1,
            "name": "Semaine 1",
            "modules": [
                _module("page", "Le contrat", [_written("content/"), photo], 1),
                _module(
                    "book",
                    "Le livre du cours",
                    [
                        {"type": "content", "filename": "structure", "content": "[]"},
                        _written("chapter/1/", "La formation"),
                        _written("chapter/2/", "Les effets"),
                    ],
                    2,
                ),
            ],
        }
    ]
    files, left = studyplan.to_read(studyplan.sections(contents, SITE))
    assert left == 0 and [(f.activity, f.filename) for f in files] == [
        ("Le contrat", "Le contrat.html"),
        ("Le livre du cours", "La formation.html"),
        ("Le livre du cours", "Les effets.html"),
    ]
    assert all(f.written and f.readable and f.address.startswith(SITE) for f in files)


def test_a_book_of_many_chapters_leaves_room_for_the_slides():
    chapters = [_written(f"chapter/{k}/", f"Chapter {k}") for k in range(80)]
    slides = [
        _module(
            "resource",
            f"Lecture {k}",
            [{
                "type": "file",
                "filename": f"lecture{k}.pdf",
                "filesize": 1000,
                "fileurl": f"{SITE}/webservice/pluginfile.php/{k}/lecture{k}.pdf",
            }],
            100 + k,
        )
        for k in range(45)
    ]  # fmt: skip
    contents = [
        {"section": 1, "name": "General", "modules": [_module("book", "The book", chapters), *slides]}
    ]
    files, left = studyplan.to_read(studyplan.sections(contents, SITE))
    assert sum(f.written for f in files) == studyplan.FILES_MOST - 45 and left == 80 - 15
    assert sum(not f.written for f in files) == 45  # every lecture, though the book comes first
