"""
English, French (DECISIONS.md, D10), Italian (D34) and Spanish (D201): every sentence the
code marks for translation has an entry in each language, in the server's catalogues
(cps/locales/fr.py, it.py, es.py) and in the scripts' (static/i18n.js); entries keep their
{placeholders}; and a French, Italian or Spanish plan's pages are in its language.
"""

from __future__ import annotations

import ast
import re
from datetime import date
from pathlib import Path

import pytest

from cps import (
    ai_costs,
    crests,
    daycards,
    drawings,
    focusplaces,
    headquarters,
    i18n,
    news,
    service,
    studymethods,
    tips,
    usage,
    weekly,
)
from cps.locales.es import MESSAGES as SPANISH
from cps.locales.fr import MESSAGES
from cps.locales.it import MESSAGES as ITALIAN

CATALOGUES = {"fr": MESSAGES, "it": ITALIAN, "es": SPANISH}

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "cps"
CALLS = {"_", "_n", "translate", "translate_plural", "_h"}


def _strings(node: ast.AST) -> list[str]:
    return [
        a.value
        for a in getattr(node, "args", [])[:2]
        if isinstance(a, ast.Constant) and isinstance(a.value, str)
    ]


def python_sentences() -> set[str]:
    found: set[str] = set()
    for path in SRC.rglob("*.py"):
        if "locales" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            if name in CALLS:
                strings = _strings(node)
                found.update(strings if name in ("_n", "translate_plural") else strings[:1])
    return found


_LITERAL = r"""("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')"""
TEMPLATE_CALL = re.compile(r"\b(_n|_h|_)\(\s*" + _LITERAL + r"(?:\s*,\s*" + _LITERAL + r")?")


def template_sentences() -> set[str]:
    found: set[str] = set()
    # AUDIT 152: the share cards' SVG templates hold sentences too (D221).
    for path in [*(SRC / "web" / "templates").glob("*.html"), *(SRC / "web" / "templates").glob("*.svg")]:
        for name, first, second in TEMPLATE_CALL.findall(path.read_text(encoding="utf-8")):
            found.add(ast.literal_eval(first))
            if name == "_n" and second:
                found.add(ast.literal_eval(second))
    return found


def indirect_sentences() -> set[str]:
    """Words kept in tables and translated where they are shown (`_(word)`)."""
    from cps.web import app as web

    return {
        *service.KIND_LABELS.values(),
        *(v for v in service._SESSION_VERBS.values()),
        *(step for steps in service.SHORT_STEPS.values() for step in steps),  # D341
        *(label for _, label in service.ACTIVITY_KINDS),
        *service.DAY_WORDS.values(),
        *service.DAY_SCORES.values(),  # D381
        *(question for _key, question, _answers in service.YOURS),  # D382
        *(words for _key, _question, answers in service.YOURS for _v, *both in answers for words in both),
        *service.DAY_PARTS.values(),
        *service.SPARK_KEEPS_IDEAS,  # D388
        *(label for _, label in service.MILESTONES),
        *service.WEEKDAY_NAMES,
        *web.OUTCOME_WORDS.values(),
        *web.RECALL_WORDS.values(),
        *web.LEARN_WORDS.values(),  # a lecture missed, learned (D343)
        *(word for _, word in web.FAMILIARITY),
        *web.TASK_NOTICES.values(),
        *web.NETWORK_NOTICES.values(),
        *web.CARD_WORDS.values(),
        *web.CARD_NOTICES.values(),
        *web.SETTINGS_NOTICES.values(),  # Settings' pages (D103)
        *web.CLASS_NOTICES.values(),  # a class's link (D104)
        *service.REPORT_REASONS.values(),
        *service.EFFORT_WORDS.values(),
        *service.PROGRESS_WORDS.values(),
        *tips.sentences(),  # the tips' text, translated where it is shown (D62)
        *weekly.sentences(),  # the weekly notes (D64)
        *headquarters.sentences(),  # the kinds of page and their usual pieces (D375)
        *studymethods.sentences(),  # the study methods (D225)
        *focusplaces.sentences(),  # the places a focus session is spent in (D320)
        *(words for pact in service.FOCUS_PACTS.values() for words in pact),  # its pacts and bells (D323)
        *service.FOCUS_BELLS.values(),
        *news.sentences(),  # what is new in the app (D286, D311)
        *(x.name for x in drawings.SCENES.values()),  # what the app's own drawings are of (D345)
        *ai_costs.PARTS.values(),  # the parts of the app that ask a model (D312)
        *(label for _, _, label in ai_costs.MATERIAL),
        *(words for _, words in service.TASK_EVERY + service.TASK_REMIND),  # a task's choices (D304)
        *service.NUDGE_WORDS.values(),  # the kinds of Spark's notifications (D295)
        service.PLEDGE_WHY,  # the pledge's one claim (D227)
        *service.ROUTINE_SAYS.values(),  # what Spark says about the week (D70)
        *service._INSIGHT_TITLES.values(),  # the insights (D80)
        *service._INSIGHT_HOW.values(),
        *service._BEST_PART.values(),
        *service._PDF_ERRORS.values(),  # why a PDF gave no text (D90)
        *service._NOTES_ERRORS.values(),  # why a file of notes gave no text (D134)
        *(label for _, label in usage.PARTS),  # the parts of the app counted (D96)
        *(title for _, title in service.STUDENT_GROUPS),  # the owner's list of students (D334)
        *(*service.SETTING_UP.values(), *service.STUDENT_HAS),
        # What new students bring and why it was refused, on the owner's page (D353); the refusals themselves.
        *service.BROUGHT_STEPS.values(),
        *(set(service.BROUGHT_WAYS.values()) - {"Pegasus", "ADE", "Hyperplanning", "Outlook"}),  # but names
        *(words for label, sentences in service.BROUGHT_WHY.values() for words in (label, *sentences)),
        *service.SECTION_HINTS.values(),  # each section's line on its first visit (D97)
        *(words for _, *said in service.TODAY_WIDGETS for words in said),  # Edit Today's (D155; AUDIT 260)
        # Appearance's themes and accents (D156, D222; AUDIT 151: Spanish had none)
        *(words for t in service.LIGHT_THEMES + service.DARK_THEMES for words in t[1:]),
        *(name for _, name in service.ACCENTS),
        service.JOINED_HINT,  # Community's for a student with a handle (AUDIT 82)
        *(words for q in service.FIT_QUESTIONS for words in (q[1], q[2], q[4])),  # Today's questions (D98)
        *service.FOCUS_HOWS.values(),  # the ways offered before the timer (D377)
        *(idea for ideas in service._AIM_IDEAS.values() for idea in ideas),  # aims to tap (D178)
        *service._FOCUS_VERBS.values(),  # the focus page's sentence (D169; AUDIT 239: Spanish had none)
        # The sounds, the rings and the avatar's accessories (D206, D207).
        *(name for _, name, _ in service.FOCUS_SOUNDS + service.REWARD_RINGS + service.REWARD_ACCESSORIES),
        *(words for _, _, words in service.GIFTS),
        # The crests (D189): each badge's name and what earns it, the groups, the levels.
        *(words for f in crests.FAMILIES for words in (f.name, f.how)),
        *(words for r in crests.RARES for words in (r.name, r.how)),
        *(words for _, name, line in crests.GROUPS for words in (name, line)),
        *crests.LEVEL_NAMES,
        # The card of the day (D425): its trials, and the constellations of the gold ones.
        *(words for t in daycards.TRIALS.values() for words in (t.name, t.says)),
        *daycards.SKIES,
    }


@pytest.mark.parametrize("lang", sorted(CATALOGUES))
def test_every_marked_sentence_has_an_entry_in_each_language(lang):
    pytest.importorskip("fastapi")
    wanted = python_sentences() | template_sentences() | indirect_sentences()
    assert len(wanted) > 300  # the extraction found the app, not nothing
    missing = sorted(wanted - CATALOGUES[lang].keys())
    assert not missing, f"no {lang} for:\n" + "\n".join(missing)


def test_the_languages_have_the_same_sentences():
    """AUDIT 260: Spanish, translated last, lacked 88 that French and Italian had, kept in tables."""
    french, *others = (set(words) for words in CATALOGUES.values())
    for other in others:
        assert not (french ^ other), sorted(french ^ other)


@pytest.mark.parametrize("lang", sorted(CATALOGUES))
def test_translations_keep_their_placeholders_and_add_none(lang):
    for english, said in CATALOGUES[lang].items():
        assert set(re.findall(r"\{(\w+)\}", english)) == set(re.findall(r"\{(\w+)\}", said)), english
        assert said.strip() and said == said.strip(), english
        # Markup survives translation: the same tags, in the same number.
        assert sorted(re.findall(r"</?\w+", english)) == sorted(re.findall(r"</?\w+", said)), english


SCRIPT_CALL = re.compile(r"\bt\(\s*" + _LITERAL)


@pytest.mark.parametrize("lang", ["FR", "IT", "ES"])
def test_the_scripts_words_are_in_each_language(lang):
    static = SRC / "web" / "static"
    script = (static / "i18n.js").read_text(encoding="utf-8")
    catalogue = script.split(f"const {lang} = {{", 1)[1].split("\n};", 1)[0]
    keys = {ast.literal_eval(k) for k in re.findall(r'^\s*("(?:[^"\\]|\\.)*"):', catalogue, re.M)}
    used = set()
    for path in static.glob("*.js"):
        used |= {ast.literal_eval(s) for s in SCRIPT_CALL.findall(path.read_text(encoding="utf-8"))}
    # Words the calendar keeps in tables and passes through t().
    calendar = (static / "calendar.js").read_text(encoding="utf-8")
    for table in ("KIND_WORDS", "OUTCOMES"):
        line = next(x for x in calendar.splitlines() if x.startswith(f"const {table} ="))
        used |= {ast.literal_eval(s) for s in re.findall(r'"[A-Z][^"]*"', line)}
    used |= {"Study"}
    assert used and not sorted(used - keys), sorted(used - keys)


def test_dates_numbers_and_plurals_in_each_language():
    day = date(2026, 10, 5)
    assert i18n.format_date(day) == "Monday 5 October" and i18n.format_date(day, "day_short") == "5 Oct"
    with i18n.use("fr"):
        assert i18n.format_date(day) == "lundi 5 octobre" and i18n.format_date(day, "short") == "lun. 5 oct."
        assert (
            i18n._n("{n} day", "{n} days", 0) == "0 jour" and i18n._n("{n} day", "{n} days", 2) == "2 jours"
        )
        assert i18n._("A sentence nobody translated") == "A sentence nobody translated"
    with i18n.use("it-IT"):
        assert i18n.current() == "it"
        assert i18n.format_date(day) == "lunedì 5 ottobre" and i18n.format_date(day, "short") == "lun 5 ott"
        assert i18n.format_date(date(2026, 11, 1), "month") == "novembre 2026"
        assert i18n._n("{n} day", "{n} days", 0) == "0 giorni"
        assert i18n._n("{n} day", "{n} days", 1) == "1 giorno"
        assert i18n.number(1.5) == "1,5" and i18n.number(3.0) == "3"
    assert i18n._n("{n} day", "{n} days", 0) == "0 days"
    assert i18n.current() == "en"  # the language was put back
    # With its year; French says the first of the month its own way, Spanish puts "de" before the year.
    said = {
        "en": "1 January 2027",
        "fr": "1er janvier 2027",
        "it": "1 gennaio 2027",
        "es": "1 de enero de 2027",
    }
    for lang, words in said.items():
        with i18n.use(lang):
            assert i18n.format_date(date(2027, 1, 1), "date") == words


def test_topic_names_stay_identifiers_and_are_shown_in_the_language():
    assert service.topic_words("Algebra 3 · week of 05 Oct") == "Algebra 3 · week of 5 Oct"
    with i18n.use("fr"):
        assert service.topic_words("Algebra 3 · week of 05 Oct") == "Algebra 3 · semaine du 5 oct."
        assert service.topic_words("taught before 29 Sep") == "vu avant le 29 sept."


def test_topic_names_are_shown_in_italian_too():
    with i18n.use("it"):
        assert service.topic_words("Algebra 3 · week of 05 Oct") == "Algebra 3 · settimana del 5 ott"
        assert service.topic_words("taught before 29 Sep") == "spiegato prima del 29 set"


def test_a_week_in_parts_says_its_part_in_the_language():
    # AUDIT 107, from the owner's screenshot: "semaine du 16 nov. (1 of 2)" on a French page.
    title = "Analysis 3 · week of 16 Nov (1 of 2)"
    assert service.topic_words(title) == "Analysis 3 · week of 16 Nov (1 of 2)"
    with i18n.use("fr"):
        assert service.topic_words(title) == "Analysis 3 · semaine du 16 nov. (1 sur 2)"
    with i18n.use("it"):
        assert service.topic_words(title) == "Analysis 3 · settimana del 16 nov (1 di 2)"


def test_french_speaks_to_one_student_as_tu():
    # AUDIT 108, from the owner's screenshot: the calendar's tip said "Faites glisser… votre
    # plan" beside the app's "tu". "Vous" stays where the English speaks to two or more
    # ("you both", "one of you"), and "Chez" is a preposition, not a verb.
    plural = re.compile(
        r"\b(both|each other|all of you|either of you|one of you|neither of you|the two of you|your handles"
        r"|you studied together|where you differ|you chose the same|answers[, \w]* side by side)\b",  # D428
        re.I,
    )
    formal = re.compile(r"\b(vous|votre|vos)\b|\b(?!Chez\b)[A-Z][a-zéè]+ez(-le|-la|-les|-vous)?\b")
    found = []
    for english, french in MESSAGES.items():
        words = " ".join(french) if isinstance(french, tuple) else french
        if formal.search(words) and not plural.search(english):
            found.append(english)
    assert found == []


def test_french_calls_a_study_session_a_seance():
    """AUDIT 245: twenty-four sentences said "session" beside the others' "séance". Kept: the name
    Windows gives in French to its Clock app's focus sessions."""
    said = [v for v in MESSAGES.values() if re.search(r"(?<!\{)\bsessions?\b", v, re.IGNORECASE)]
    assert [v for v in said if "l'app Horloge" not in v] == []


# What says "you" to one reader in the masculine; a classmate or "a student" in general is grammar's own.
MASCULINE = {
    "it": r"\b(te stesso|(?<!il )benvenuto|bentornato|sii il primo|(sei|eri) (non )?"
    r"(rimasto|occupato|pronto|libero|sicuro|iscritto|entrato|uscito|salito|andato|concentrato|stato tu))\b",
    "fr": r"\b((toi|moi) seul|sois le premier|bienvenu|tu (n')?(es|étais) (pas |plus |vraiment )?"
    r"(occupé|prêt|sûr|inscrit|connecté|allé|arrivé|parti|concentré|seul))\b(?!e|·)",
    "es": r"\b((ti|tú) mismo|bienvenido|sé el primero|estás (más )?"
    r"(ocupado|listo|seguro|inscrito|conectado|orgulloso|concentrado))\b",
}


@pytest.mark.parametrize("lang", sorted(MASCULINE))
def test_the_app_takes_no_reader_for_a_man(lang):
    """AUDIT 246: "Una promessa a te stesso" was the title of a step of the first run."""
    assert [v for v in CATALOGUES[lang].values() if re.search(MASCULINE[lang], v, re.IGNORECASE)] == []


def test_italian_calls_it_ia_everywhere():
    # AUDIT 235: four sentences said "AI", among them a title on the owner's page and one of the terms.
    said = [text for value in ITALIAN.values() for text in ([value] if isinstance(value, str) else value)]
    assert [text for text in said if re.search(r"\bAI\b", text)] == []


def test_italian_calls_a_topic_one_way():
    # AUDIT 323: "temi" in 40 sentences and "argomenti" in the others, for the same thing; a "tema" is a look.
    said = [
        text
        for key, value in ITALIAN.items()
        if re.search(r"\btopics?\b", str(key), re.IGNORECASE)
        for text in ([value] if isinstance(value, str) else value)
    ]
    assert len(said) > 100
    assert [text for text in said if re.search(r"\btem[ai]\b", text, re.IGNORECASE)] == []


@pytest.mark.parametrize("lang", sorted(CATALOGUES))
def test_a_summary_s_words_are_not_headed_as_the_terms_of_use(lang):
    # AUDIT 322: the glossary under a week's summary was headed "Condizioni", "Conditions", "Condiciones".
    assert CATALOGUES[lang]["Key terms"] != CATALOGUES[lang]["Terms"]
    page = Path(service.__file__).with_name("web") / "templates" / "_course_week.html"
    assert '_("Terms")' not in page.read_text(encoding="utf-8")


def test_italian_elides_the_article_before_a_number_said_with_a_vowel():
    # AUDIT 160: "il 8 gennaio" read wrong on the shared page; Italian says "l'8 gennaio".
    from cps.i18n import _, use

    with use("it"):
        assert _("Since {day}", day="8 gennaio") == "Dall'8 gennaio"
        assert _("Week of {day}", day="11 marzo") == "Settimana dell'11 marzo"
        assert _("Added {date}", date="8 ottobre") == "Aggiunta l'8 ottobre"
        assert _("Week of {day}", day="18 marzo") == "Settimana del 18 marzo"  # "diciotto"
        assert _("Week of {day}", day="1 marzo") == "Settimana del 1 marzo"
        assert _("Week of {day}", day="110") == "Settimana del 110"  # "centodieci"
    with use("fr"):
        assert _("It works until {day}.", day="8 janvier") == "Il fonctionne jusqu'au 8 janvier."  # untouched
