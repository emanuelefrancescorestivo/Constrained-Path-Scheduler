"""
The app's languages: English, French (DECISIONS.md, D10) and Italian (D34); the
front page and the account's pages in Spanish too (D193).

The English sentence is the key: `_("Add")` is "Add" in English and whatever
`cps/locales/fr.py` says in French, or "Add" again if it says nothing, so a
missing translation shows English rather than a blank. Values go in by name,
after translation, so a translator can move them: `_("{n} days", n=4)`.

The language is held per request in a context variable (`use`, or `activate` for
a web framework's middleware), not passed to every function: service code keeps
its signatures, and a test that asks for nothing gets English.

Dates are written here with each language's own names, never the operating
system's locale, which differs between Windows and Linux.
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import date
from functools import cache

LANGUAGES = {"en": "English", "fr": "Français", "it": "Italiano", "es": "Español"}
# D193 put Spanish at the door only (the front page and the account's pages); since D201 the
# whole app speaks it, so the door's languages are the app's.
FRONT_LANGUAGES = LANGUAGES
DEFAULT = "en"

_current: ContextVar[str] = ContextVar("cps_language", default=DEFAULT)


def pick(*candidates: str | None, front: bool = False) -> str:
    """The first supported language among `candidates`, each a code ("fr"), a
    regional code ("fr-CA") or an Accept-Language header; English otherwise. On the
    front page (`front`), Spanish is one of them (D193)."""
    known = FRONT_LANGUAGES if front else LANGUAGES
    for candidate in candidates:
        for part in (candidate or "").split(","):
            code = part.split(";")[0].strip().lower()[:2]
            if code in known:
                return code
    return DEFAULT


def current() -> str:
    return _current.get()


def activate(lang: str | None) -> Token[str]:
    """Set the language until `deactivate` (a middleware's pair of calls)."""
    return _current.set(lang if lang in FRONT_LANGUAGES else pick(lang))


def deactivate(token: Token[str]) -> None:
    _current.reset(token)


@contextmanager
def use(lang: str | None) -> Iterator[str]:
    token = activate(lang)
    try:
        yield current()
    finally:
        deactivate(token)


@cache
def catalogue(lang: str) -> dict[str, str]:
    if lang == DEFAULT:
        return {}
    module = importlib.import_module(f"cps.locales.{lang}")
    return dict(module.MESSAGES)


# AUDIT 160: Italian elides the article before a number said with a vowel ("otto", "ottanta",
# "ottocento", "undici"): "l'8 gennaio", "dell'11 marzo", "dall'80 %". The sentences say "il {day}",
# "del {day}"; the article is fixed once the number is in.
_IT_ELIDED = {"il": "l'", "al": "all'", "dal": "dall'", "del": "dell'", "nel": "nell'", "sul": "sull'"}
_IT_BEFORE_VOWEL = re.compile(r"\b(il|al|dal|del|nel|sul|Il|Al|Dal|Del|Nel|Sul) (?=8|11(?!\d))")


def _elide_it(text: str) -> str:
    def elided(found: re.Match[str]) -> str:
        word = found.group(1)
        short = _IT_ELIDED[word.lower()]
        return short.capitalize() if word[0].isupper() else short

    return _IT_BEFORE_VOWEL.sub(elided, text)


def _(text: str, /, **values: object) -> str:
    """`text` in the current language, with `values` filled in."""
    lang = _current.get()
    if lang != DEFAULT:
        text = catalogue(lang).get(text, text)
    if not values:
        return text
    filled = text.format(**values)
    return _elide_it(filled) if lang == "it" else filled


def _n(singular: str, plural: str, n: int | float, /, **values: object) -> str:
    """The singular or plural sentence for `n`, by the language's rule: English,
    Italian and Spanish say "1 day, 0 days" ("1 giorno, 0 giorni"), French "1 jour, 0 jour"."""
    one = n in (0, 1) if _current.get() == "fr" else n == 1
    return _(singular if one else plural, n=n, **values)


_DAYS = {
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "fr": ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"),
    "it": ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"),
    "es": ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"),
}
_MONTHS = {
    "en": (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ),
    "fr": (
        "janvier", "février", "mars", "avril", "mai", "juin",
        "juillet", "août", "septembre", "octobre", "novembre", "décembre",
    ),
    "it": (
        "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
        "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
    ),
    "es": (
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    ),
}  # fmt: skip
_SHORT_MONTHS = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "fr": ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."),
    "it": ("gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"),
    "es": ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"),
}
_SHORT_DAYS = {
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "fr": ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."),
    "it": ("lun", "mar", "mer", "gio", "ven", "sab", "dom"),
    "es": ("lun", "mar", "mié", "jue", "vie", "sáb", "dom"),
}


def weekday_name(day: date, short: bool = False) -> str:
    return (_SHORT_DAYS if short else _DAYS)[current()][day.weekday()]


def format_date(day: date, style: str = "long") -> str:
    """A date in words: "long" is "Monday 12 October" (lundi 12 octobre), "short" is "Mon 12 Oct", "day" is
    "12 October", "date" is "12 October 2026", "month" is "October 2026". Spanish puts "de" before the month
    and the year in the long forms (lunes 12 de octubre, octubre de 2026); French says the first, "1er"."""
    lang = current()
    of = "de " if lang == "es" else ""
    first = "1er" if lang == "fr" and day.day == 1 else str(day.day)
    if style == "short":
        return f"{_SHORT_DAYS[lang][day.weekday()]} {day.day} {_SHORT_MONTHS[lang][day.month - 1]}"
    if style in ("day", "date"):
        year = f" {of}{day.year}" if style == "date" else ""
        return f"{first} {of}{_MONTHS[lang][day.month - 1]}{year}"
    if style == "day_short":
        return f"{day.day} {_SHORT_MONTHS[lang][day.month - 1]}"
    if style == "month":
        return f"{_MONTHS[lang][day.month - 1]} {of}{day.year}"
    if style in ("month_name", "month_abbr"):  # on an axis (D395)
        return (_MONTHS if style == "month_name" else _SHORT_MONTHS)[lang][day.month - 1]
    return f"{_DAYS[lang][day.weekday()]} {first} {of}{_MONTHS[lang][day.month - 1]}"


def ordinal(n: int) -> str:
    """A place in an order, beside a name: 1st, 2nd, 11th; French 1er, 2e; Italian 1°; Spanish 1.º."""
    lang = current()
    if lang == "fr":
        return "1er" if n == 1 else f"{n}e"
    if lang != "en":
        return f"{n}.º" if lang == "es" else f"{n}°"
    return f"{n}th" if n % 100 in (11, 12, 13) else f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def number(value: float, digits: int = 1) -> str:
    """A number as the language writes it: 1.5 in English, 1,5 in French, Italian
    and Spanish; no trailing zero (3, not 3.0)."""
    text = f"{round(value, digits):.{digits}f}".rstrip("0").rstrip(".") if digits else str(round(value))
    return text.replace(".", ",") if current() in ("fr", "it", "es") else text
