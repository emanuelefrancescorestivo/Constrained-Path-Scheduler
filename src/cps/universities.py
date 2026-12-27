"""
The universities a student can choose from (DECISIONS.md D39).

`data/universities.tsv` is trimmed from Hipo's university-domains-list (MIT, the
notice in `data/UNIVERSITIES-LICENSE.txt`): about ten thousand universities, each
with its country and web domains. Names are mostly in English ("University of
Barcelona"), so a search also matches the domains ("unimi", "ub"), and a student may
always type a name the list does not have: choosing from the list only makes it
likelier that classmates write it the same way. `MORE` and `SHARED` are ours:
universities the list lacks (AUDIT 267).

`data/universities-it.tsv` is ours too (D363): Italy's, each under the name its students
call it by and its site gives, with the domain it is at now, the other names it goes by,
the list's among them, and its Moodle where the usual addresses would miss it. Names:
the list of the universities in Italy on Italian Wikipedia, 2026-12-27; domains: each
one's home page, opened the same day, but for four whose site did not answer here
(Parthenope, Politecnica delle Marche, Stranieri di Perugia, IUL); Moodles: a page of
each university that names it.

The student's own country comes first, from the plan's time zone (the time-zone
database's own table, in `tzdata`, a dependency already).
"""

from __future__ import annotations

import functools
import re
import unicodedata
from dataclasses import dataclass, replace
from importlib import resources


@dataclass(frozen=True)
class University:
    name: str
    country: str  # ISO 3166 code, "IT"
    domains: tuple[str, ...]
    also: tuple[str, ...] = ()  # the other names it goes by: "La Statale", "University of Milan"
    moodle: str = ""  # the address of its Moodle, less "https://", when it is not a usual one

    @property
    def flag(self) -> str:
        """The country's flag, as two regional-indicator letters (no words to translate)."""
        return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in self.country if "A" <= c <= "Z")


# AUDIT 267: universities the list lacks, France's most of all, which merged most of its own after
# the list was made: PSL, whose students are the pilot, wrote their university each their own way
# and were told no Moodle was found. Each under the name its own site gives itself and that site's
# domain, looked at on 2026-12-24 (Rennes' answered a browser only). The names from before the mergers
# stay: profiles hold them.
MORE = (
    ("FR", "Université PSL", ("psl.eu",)),
    ("FR", "Sorbonne Université", ("sorbonne-universite.fr",)),
    ("FR", "Université Paris Cité", ("u-paris.fr",)),
    ("FR", "Institut Polytechnique de Paris", ("ip-paris.fr",)),
    ("FR", "Université Paris-Panthéon-Assas", ("assas-universite.fr",)),
    ("FR", "Université Sorbonne Nouvelle", ("sorbonne-nouvelle.fr",)),
    ("FR", "CY Cergy Paris Université", ("cyu.fr",)),
    ("FR", "Université Gustave Eiffel", ("univ-eiffel.fr",)),
    ("FR", "Université de Bordeaux", ("u-bordeaux.fr",)),
    ("FR", "Université de Lille", ("univ-lille.fr",)),
    ("FR", "Université de Rennes", ("univ-rennes.fr",)),
    ("FR", "Université Savoie Mont Blanc", ("univ-smb.fr",)),
    ("FR", "Université Polytechnique Hauts-de-France", ("uphf.fr",)),
)
# Schools of the list whose courses are on their university's Moodle: moodle.psl.eu lists
# each of these by name on its first page.
SHARED = {
    "Université Paris-Dauphine (Paris IX)": ("psl.eu",),
    "Ecole Normale Supérieure de Paris": ("psl.eu",),
    "Ecole Nationale Supérieure des Mines de Paris": ("psl.eu",),
    "Ecole Supérieure de Physique et de Chimie Industrielles": ("psl.eu",),
    "Ecole Nationale Supérieure de Chimie de Paris": ("psl.eu",),
}


def fold(text: str) -> str:
    """Lower case, without accents or punctuation: "Université Lyon-1" is "universite lyon 1"."""
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", plain).split())


# An Italian university's name in full and for short, whatever its site calls it: "Università degli Studi
# di Padova" is the Università di Padova.
_IN_FULL = re.compile(r"^universita (?:degli studi )?")
_FULL_AND_SHORT = ("universita degli studi ", "universita ")


def _italian() -> list[University]:
    text = (resources.files("cps") / "data" / "universities-it.tsv").read_text(encoding="utf-8")
    rows = (line.split("\t") for line in text.splitlines())
    return [
        University(name, "IT", tuple(own.split(",")), tuple(a for a in also.split(";") if a), moodle)
        for name, own, also, moodle in rows
    ]


@functools.cache
def _all() -> tuple[tuple[University, frozenset[str], frozenset[str], str], ...]:
    """Every university, with the words a search matches (its names' and domain labels), its names
    without accents, and what it is called for short: its first domain's first word ("unibo")."""
    text = (resources.files("cps") / "data" / "universities.tsv").read_text(encoding="utf-8")
    italian = _italian()
    known = {fold(n) for uni in italian for n in (uni.name, *uni.also)}
    listed = [University(name, country, own) for country, name, own in MORE]
    for line in text.splitlines():
        country, name, domains = [*line.split("\t"), "", ""][:3]
        if country != "IT" or fold(name) not in known:  # under its own name, above
            listed.append(University(name, country, tuple(d for d in domains.split(",") if d)))
    out = []
    for uni in (*italian, *listed):
        if uni.name in SHARED:
            uni = replace(uni, domains=(*uni.domains, *SHARED[uni.name]))
        labels = [fold(d.split(".")[0]) for d in uni.domains]
        names = {fold(n) for n in (uni.name, *uni.also)}
        if uni.also:
            names |= {_IN_FULL.sub(way, n) for n in names if _IN_FULL.match(n) for way in _FULL_AND_SHORT}
        words = frozenset([*labels, *(w for n in names for w in n.split())])
        out.append((uni, words, frozenset(names), (*labels, "")[0]))
    return tuple(out)


def search(query: str, country: str | None = None, limit: int = 8) -> list[University]:
    """Universities whose name or domain has every word of `query` as a word's
    start; the student's country first, then whole-word matches, then names
    starting with the query."""
    terms = fold(query).split()
    if not terms or len("".join(terms)) < 2:
        return []
    whole = " ".join(terms)
    found = []
    for uni, words, names, _short in _all():
        if all(any(w.startswith(t) for w in words) for t in terms):
            exact = all(t in words for t in terms)  # "unibo" is Bologna's own domain, not Bocconi's start
            begins = any(n.startswith(whole) for n in names)
            found.append(((uni.country != country, not exact, not begins, len(uni.name)), uni))
    found.sort(key=lambda x: x[0])
    return [uni for _key, uni in found[:limit]]


def canonical(name: str, country: str | None = None) -> University | None:
    """The list's university with this name, or going by it (ignoring case and accents), if any;
    one in the student's country first."""
    folded = fold(name)
    matches = [uni for uni, _words, names, _short in _all() if folded in names]
    matches.sort(key=lambda u: u.country != country)
    return matches[0] if matches else None


def called(name: str, country: str | None = None) -> University | None:
    """`canonical`, or the one university that goes by this short name, the student's country
    first: "PSL" is Université PSL, "unibo" the University of Bologna. None when more than one
    could be meant ("mines", a word of many French schools' names)."""
    found = canonical(name, country)
    short = fold(name)
    if found is not None or not short or " " in short:
        return found
    for near in (True, False):
        meant = [
            (uni, own)
            for uni, _words, names, own in _all()
            if (uni.country == country or not near)
            and (own == short or any(short in n.split() for n in names))
        ]
        if meant:
            return meant[0][0] if len(meant) == 1 and meant[0][1] == short else None
    return None


@functools.cache
def _zones() -> dict[str, str]:
    text = (resources.files("tzdata") / "zoneinfo" / "zone.tab").read_text(encoding="utf-8")
    zones = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            parts = line.split("\t")
            if len(parts) >= 3:
                zones[parts[2]] = parts[0]
    return zones


def country_of_zone(tz: str) -> str | None:
    """The country a time zone belongs to ("Europe/Rome" is "IT"); None for zones
    such as "UTC"."""
    return _zones().get(tz)
