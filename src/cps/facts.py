"""
What a lecture says that a game can ask, whatever its subject (DECISIONS.md D346): what a word means, the year
of a thing, what stands under a title. Read by rules from the text the app keeps of a file, slides or notes, in
the languages it speaks; no model, no cost, nobody's consent to ask, and the same text gives the same facts.

The rules would rather find little than ask nonsense, for nobody reads a fact before it is played: a title
that says nothing alone ("Consequences: ..."), a book of the bibliography, the dates of the exams, a teacher
speaking ("So this is a..."), a sentence the page cuts short make none. What the lecture says is asked as it
says it, right or wrong.

- `term`: "Term: what it is", "A term is a ..." (the flashcards' rules, `cardmaker`, held to more).
- `year`: a sentence with one year in it, which is hidden; and, where the event is short enough to be read on
  a line of time, what happened then.
- `group`: a title and the points under it.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise

from . import cardmaker

RULES = 1  # raised when the rules find more or less: what is kept with a lecture's text is worked out again
MOST = 20  # facts of a kind from one file, spread over it when there are more
KINDS = ("term", "year", "group")
GAP = "[…]"  # where the year was, as on a card with a gap
TERM_WORDS = 6
SAID = (12, 170)  # characters of what a term is: fewer say nothing, more are no answer to choose
SENTENCE = (24, 170)  # of a sentence whose year is hidden
EVENT_MOST = 64  # of what stands beside a year on a line of time
ITEMS = (3, 9)
ITEM = (3, 90)
YEARS = (500, 2029)
NOW = 2020  # from this year on, a day and a month are more often a lesson's than history's


@dataclass(frozen=True, slots=True)
class Fact:
    """`key` is a term, a sentence with `GAP` where its year was, or a title; `said` what the term is, the
    year, or the points under the title. `event` is a year's event in a few words, "" where it has none."""

    kind: str
    key: str
    said: tuple[str, ...]
    event: str = ""

    @property
    def id(self) -> str:
        return hashlib.sha256(f"{self.kind}|{self.key}|{'|'.join(self.said)}".encode()).hexdigest()[:10]


# --------------------------------------------------------------------------------------------- #
# What is no fact of the subject
# --------------------------------------------------------------------------------------------- #

# Words that name nothing without the page they stand on: "Consequences: the civilians…". With what they are
# of, some do: "Principle of subsidiarity", "Théorie de la relativité".
_LABELS = """
advantage aim application assumption author background benefit case cause challenge characteristic comment
comparison component concept condition consequence content context course criterion criticism data date definition
description difference discussion drawback duration effect element evidence example exception explanation extension
fact factor feature figure focus form formula function goal group history hypothesis idea image implication
importance input instrument interpretation issue item law level limit literature loss material meaning means
measure method model motivation name nature number object objective observation origin output part period phase
place point population premise principle problem procedure process product proof property purpose quality quantity
question reality reason relation remark requirement resource response result role rule sample scale scope sector
situation solution source stage state step strategy strength structure style subject system table technique
technology test theme theory thesis time tool treatment type unit use value variable variant view weakness way
word work
action aide apport attention avantage besoin bilan but cadre calendrier caracteristique cas chapitre choix cible
citation commentaire comparaison composante composition concept conclusion condition consequence conseil constat
contenu contexte contrainte critere critique definition demarche demonstration deroulement developpement difference
difficulte
domaine donnee duree effet element enjeu etape etat evaluation evolution exemple explication facteur finalite fin
fonction fonctionnement forme formule groupe histoire hypothese idee illustration image inconvenient indication
interet interpretation limite lieu matiere mecanisme mesure methode methodologie mission modele moment mot moyen
nature niveau nom notion objectif objet observation operation origine outil partie periode phase plan point
population pratique principe probleme problematique procede processus produit propriete qualite question raison
rapport realisation regle relation remarque reponse resultat role secteur sens situation solution source
strategie structure sujet symptome synthese systeme tableau technique temps terme theme theorie these traitement
travail type unite usage utilisation valeur variante vie
ambito approccio argomento aspetto autore bisogno caratteristica caso causa commento compito componente
conclusione concausa concetto condizione confronto conseguenza contenuto contesto criterio critica dato
definizione descrizione differenza dimensione dimostrazione durata eccezione effetto elemento esempio esito evoluzione
fase fattore figura
fine finalita fondamento fonte forma formula funzione gruppo idea immagine importanza indice ipotesi legge limite
livello luogo materia meccanismo metodo mezzo misura modalita modello momento motivo natura nome nozione numero
obiettivo oggetto operazione origine osservazione parte periodo pratica principio problema procedura processo
prodotto proprieta punto qualita ragione rapporto regola relazione requisito risposta risultato ruolo scelta scopo
senso significato sintomo sistema situazione soluzione stato storia strategia strumento struttura svantaggio
svolta tecnica tema tempo teoria termine tipo tipologia uso valore vantaggio variante vincolo
ambito apartado aspecto autor caracteristica caso causa clase comentario comparacion componente concepto
conclusion condicion consecuencia contenido contexto criterio critica dato definicion demostracion desarrollo
descripcion
desventaja diferencia dificultad duracion efecto ejemplo elemento enfoque estado estrategia estructura etapa excepcion
evolucion explicacion factor fase figura fin finalidad forma formula fuente funcion grupo hipotesis historia idea
imagen importancia indice ley limite lugar materia mecanismo medio metodo modelo momento motivo naturaleza nivel
nombre nocion objetivo objeto observacion origen parte periodo pregunta principio problema procedimiento proceso
producto propiedad punto razon regla relacion requisito respuesta resultado sentido significado sintoma sistema
situacion solucion tabla tecnica tema teoria termino tiempo tipo uso valor variante ventaja
"""
# These name nothing even with what they are of: "Overview of the material", "Exemple de contrat".
_NEVER = """
abstract activity agenda announcement answer appendix aside assignment attendance bibliography bottom chapter clue
colophon con cover credit deadline detour diagram digression disclaimer discuss due email enrollment exam example exercise extract
figure further given
goal grade handout head hint homework illustration instruction instructor introduction introductory intuition
intuitively keyword learning lecture lecturer left lesson link logistic materials midterm module multimedia nota note
office
organization outline overview page picture plan prerequisite presenter pro professor proof question quiz quote reading
recall recap reference related reminder review right room schedule section semester session slide staff step student
summary syllabus table takeaway task teacher teaching teaser text textbook thus tip title today top topic tutorial
update video warning week monday tuesday wednesday thursday friday saturday sunday
lundi mardi mercredi jeudi vendredi samedi lunedi martedi mercoledi giovedi venerdi sabato lunes martes miercoles
jueves viernes
adresse annexe auteur autre bibliographie chapitre consigne contact controle cours date devoir diapositive document
encadre enseignant etudiant evaluation examen exemple exercice exp extrait fiche figure horaire introduction
lecture lien matiere module note objectif ouvrage page partiel plan presentation preuve professeur programme rappel
reference remarque responsable ressource resume salle schema seance section semaine semestre site sommaire sujet
support tableau texte titre travaux video voir
allegato altro appello attivita aula avviso avvertenza bibliografia capitolo compito contatto corso data
diapositiva dispensa docente email esame esempio esercizio esercitazione fonte frequenza immagine indicazione
indice informazione introduzione lezione libro link manuale materiale modulo multimediale nota orario pagina parziale
premessa
presentazione professore programma prova quesito ricevimento riepilogo riferimento risorsa riassunto scheda sede
semestre sessione settimana slide sommario studente tabella testo titolo tutor unita vedi video
actividad alumno anexo apuntes asignatura aula autor aviso ayuda bibliografia capitulo clase contacto curso
diapositiva ejemplo ejercicio enlace esquema evaluacion examen ficha figura horario imagen indicacion indice
informacion introduccion leccion lectura libro manual material modulo nota pagina parcial practica presentacion
profesor profesora programa prueba recurso referencia repaso resumen sala seccion semana semestre sesion tabla tarea
temario texto titulo tutoria unidad vease ver video
"""
# These only say how much it matters: "Special case", "Idée principale".
_HOW_MUCH = """
bad basic best better big classic common core final exciting first general good great important interesting key last
little main major minor new next old only other possible recent second simple small special specific
autre bon dernier final general grand important interessant meilleur nouveau petit premier principal principale
principaux recent second seconde simple special
altro buono finale generale grande importante interessante migliore nuovo piccolo possibile primo principale
recente secondo semplice speciale ultimo
bueno final general gran importante interesante mejor nuevo otro posible primero principal reciente segundo sencillo
ultimo
"""
# A sentence of somebody speaking, or one that leans on what was said before: "So this is a…", "And there…",
# "Dans ce cas…". No term begins so.
_LEANING_WORDS = """
so and but or now here there then this that these those it he she they we you one none some all any each every
both either neither many much most more less few several another such same other what which who whom whose why how
when where whether if because since although though while as than not no yes ok okay well first second third next
last finally also just only even still again already always never often maybe perhaps actually basically obviously
clearly conceptually consider suppose recall remember instead therefore hence thus however moreover previously currently
in on at to of for with by from about into over under after before between during without
my your our their his her its is are was were be been do does did has have had can could will would should may
might must let show prove verify justify explain describe list listed turns
donc ainsi alors mais et ou or car ce cet cette ces ceci cela ca il elle on nous vous ils elles je tu qui que quoi
dont quand comme comment pourquoi si puis ensuite enfin d'abord aussi meme tres plus moins tout toute tous toutes
chaque plusieurs certains certaines autre autres quel quelle quels quelles dans en pour avec sans sur sous par de
chez entre vers selon apres avant pendant depuis lorsque ici voici voila son sa ses mon ma mes notre votre leur
leurs est sont etait ont a soit soient notons posons considerons supposons montrons rappelons remarquons montrer
verifions verifier justifier demontrer expliquer calculer oubliez n'oubliez autrement finalement toutefois cependant
pourtant parfois souvent ceux celui celle celles
quindi cosi allora ma ed e o oppure pero percio dunque questo questa questi queste quello quella quelli quelle cio
esso essa essi esse lui lei noi voi loro io tu chi che cui quando come dove perche se poi infine anche ancora
molto molti molte piu meno tutto tutta tutti tutte ogni ciascuno alcuni alcune altro altra altri altre quale quali
in nel nella nei nelle nell con senza su sul sulla per da dal dalla di del della a al alla tra fra verso secondo
dopo prima durante qui ecco suo sua suoi sue mio nostro vostro e sono era hanno ha sia siano consideriamo supponiamo
ricordiamo dimostrare dimostriamo mostrare mostriamo verificare verifichiamo calcolare infatti pertanto tuttavia inoltre
ovvero ossia finalmente
asi entonces pero y e o u pues este esta esto estos estas ese esa eso esos esas aquel aquella el ella ellos ellas
nosotros yo tu quien que cual cuando como donde porque si luego finalmente tambien muy mas menos todo toda todos
todas cada algunos algunas otro otra otros otras en con sin sobre por para de del al hacia segun despues antes
durante aqui su sus mi nuestro es son era ha han sea sean consideremos supongamos recordemos demostrar
mostrar verificar calcular ademas asimismo aunque
"""
# What a lecture says of itself, not of its subject: who teaches it, where, what counts, whose pictures these are.
_OF_COURSE = re.compile(
    r"""(?:©|\bcopyright\b|all\srights|creative\scommons|\bcc[\s-]by\b|isbn|issn|\bdoi\b|https?:|www\.|licen[cs]ed?\b
    |opencourseware|courtesy\sof|adapted\sfrom|image\s(?:removed|by|credit)|photo(?:graph)?\sby|figure\sby
    |wiki(?:pedia|media)|\bsources?\s?:|\bfonti?e?\s?:|\bfuente\s?:|released\sunder|translated\sby|\btrad(?:uit|otto|\.)
    |office\shours?|lecture\snotes?|sheet\sof\snotes|\bquiz(?:zes)?\b|midterm|final\sexam|problem\ssets?|homework|grading|prerequisit|syllabus
    |(?:fall|spring|winter|summer|autumn)\s(?:term\s)?\d{4}|semest[er]+i?\b|\bsession[ei]?\s(?:estiva|autunnale|invernale|d.exam)
    |ann[ée]e\suniversitaire|anno\saccademico|\ba\.?\s?a\.?\s\d|curso\s(?:acad[eé]mico|\d{4})
    |licence\s[123]\b|master\s[12]\b|\bprof(?:esseur|essore|essoressa|esora?|essor)?\b\.?|\bdr\.|\bdott\.|docente\b|enseignant
    |facult[ée]\b|facolt[àa]\b|facultad|\buniversit[àéy]|universidad|d[ée]partement\sd|dipartimento|departamento
    |bibliogra|libro\sdi\stesto|manuale\sdi\b|\bthe\stextbook|\bcollege\b|\bta\b|\bcourse\s(?:staff|website|project)
    |\bassignments?\b|\benrol|gradescope|\bpiazza\b|\bcanvas\b|\bmoodle\b|\bzoom\b|\bdue\s(?:on|date|by|in)\b
    |\besame\s(?:scritto|orale|finale)|\bexamen\s(?:final|partiel|parcial|écrit|oral)|contr[ôo]le\scontinu
    |\b(?:chapter|chapitre|capitolo|cap[ií]tulo|slides?|diapo\w*|page|lecture|lesson|lezione|le[çc]on|tema|td|tp|cm)\s?n?[°º]?\s?\d
    |\bthis\s(?:book|chapter|class|course|lecture|textbook)\b|\bce\s(?:cours|chapitre|livre)\b
    |\bquesto\s(?:corso|capitolo|libro)\b|\beste\s(?:curso|cap[ií]tulo|libro)\b|\bwelcome\b|\bplease\b|bienven|benvenut
    |introducti[fv]|introduttiv|introductor[iy]|\bvous\sallez\b|\bci\s?-\s?(?:dessus|dessous|contre|apr[èe]s|joint)|\b\d{1,2}\s?h\s?\d{2}\b
    |\bmy\b|\bmon\b|registered\strademark|conference\son\b|\bproceedings\b|\bjournal\sof\b|publications\suniversitaires
    |^(?:orange|green|blue|red|black|yellow|gr[ae]y|purple|dashed|dotted|solid)\s(?:line|curve|dot|point|box|area|arrow|region|bar)e?s?$|\bpp?\.\s?\d|\bpag\.|\bfig(?:ure|ura)?s?\.?\s?\d|\btab(?:le|ella|la|leau)?\.?\s\d|\bvoir\s|\bsee\s|\bvedi\s|\bcfr?\b\.?)""",
    re.I | re.X,
)
# A book or an article: "Smith J. (1998)", "2nd ed.", "P.U.F., 2012", "Rossi M., Il diritto, Torino 1999".
_BOOK = re.compile(
    r"""(?:^\W*\[\d+\]|\bpp\.?\s?\d|\b\d{1,3}\(\d{1,3}\)|\bet\sal\b|\bin-\d|\bvol\.|\bcoll\.|\bdir\.|\bn°\s?\d|\b(?:[A-Z]\.){2,}|\beds?\.|\b[ée]d\.
    |\d(?:st|nd|rd|th|e|[ªº°])\s(?:ed|[ée]d)|\b(?i:press|publish\w*|[ée]ditions?|editrice|editorial|presses|verlag|classics|library)\b
    |\b(?:Dalloz|Dunod|Colin|Gallimard|Seuil|Laterza|Mulino|Giuffr\w+|Giappichelli|Cedam|Utet|Einaudi|Hoepli|Mondadori
    |McGraw|Pearson|Springer|Wiley|Elsevier|Routledge|Cambridge|Oxford|Harvard|Penguin|Droz|PUF|LGDJ|Ariel|Tecnos|Alianza)\b
    |\b(?:Paris|London|Londres|Milano|Torino|Roma|Bologna|Napoli|Madrid|Barcelona|New\sYork|Berlin|Lyon)\s?(?::|,?\s\d{4})
    |^\W?(?:[A-Z][\w’'-]*\.?-?\s?){0,2}[A-Z]\.\s?-?(?:[A-Z]\.\s?)*[A-ZÀ-Þ][\w’'-]+\s?(?:,|&|\.\s|et\s|and\s|e\s|y\s|\(|\[)
    |\b[A-Z](?:\s[A-Z])?\s[A-Z][a-zà-ÿ]+,\s[A-Z](?:\s[A-Z])?\s[A-Z][a-zà-ÿ]+\b
    |^\W?[A-ZÀ-Þ][\w’'-]+,?\s[A-Z](?:[.,-]|\s[A-Z]\b)|^[A-Z][a-zà-ÿ]+,\s[A-Z][a-zà-ÿ]+\.\s)""",
    re.X,
)
_MAIL = re.compile(
    r"[\w.+-]+@[\w-]+|\b\w+\.(?:com|org|net|edu|fr|it|es|eu|ch|be|uk)\b|\.\s?(?:com/|pdf\b|html?\b)", re.I
)
# A line of the table of contents: "The dual form . . . . 69", "Chez les eucaryotes 45".
_CONTENTS = re.compile(r"(?:\.\s?){3,}|(?:\.\s){2,}|[^\W\d_]{4,}\s\d{1,3}$")
_PUBLISHED = re.compile(r"[,(]\s?(?:19|20)\d\d\)?$|\bby\s[A-Z]\.\s")  # "Lippincott Williams & Wilkins, 2007"
# An accent alone, a sign lost, somebody who breaks off, a sentence whose spaces are gone.
_LOOSE = re.compile(r"[´`¨ˆ˜¸]|\ufffd|\w--(?:\s|$)|[^\W\d_]{26,}")
# Words a formula has been glued to, "SoitA", "deK": one is a name ("PhD", "MeV"), two a page badly read.
_GLUED = re.compile(r"\b(?:[A-ZÀ-Þ][a-zà-ÿ]+|[a-zà-ÿ]{2,})[A-Z]\b")
# The signs a list is marked with in fonts of signs, read as letters or as nothing the page shows.
_MARKS = re.compile(r"^[ \t]*(?:[\uE000-\uF8FF◆❖◇✓✔✗➤➔▸∙]|Ø(?=[A-ZÀ-Þ]))[ \t]*", re.M)
# The signs of a formula: read out of its page it is no sentence. The flashcards and Fill the gap have those.
_SIGNS = re.compile(r"[\U0001D400-\U0001D7FF∈∉∑∏∫∇‖⟨⟩≠∀∃∂√∞≡⊂⊆∪∩⊕⊗∗∘⋅←↦↪=<>≤≥^_{}|\\]")
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_LETTERS = re.compile(r"[^\W\d_]")
_BULLET = re.compile(r"^\s*(?:[-*•▪◦●■➢►▶‣⁃–—·+✓✔➔→§❖□○]\s*|\(?\d{1,2}[.)]\s+|\(?[a-z][.)]\s+)")
# "3.5. ", "A. ", "IV) ": the number of a part, before its name.
_COUNTED = re.compile(r"^\s*(?:\d{1,2}(?:\.\d{1,2})+\.?|\d{1,2}[.)]|[A-Z][.)]|[IVX]{1,5}[.)])\s+(?=\S)")
_HEAD = re.compile(r"^#{1,6}\s+")
_CUT = re.compile(  # a line that ends here goes on elsewhere: an article, a preposition, a comma
    r"(?:[,;:(/–—-]|\b(?:a|an|the|of|to|in|on|at|by|for|with|from|and|or|that|which|as|is|are|was|were|be|than|its|"
    r"their|his|her|when|where|whose|whom|such|if|because|into|onto|between|among|through|during|every|this|these|those|"
    r"le|la|les|l|un|une|des|du|de|d|et|ou|à|au|aux|en|dans|par|pour|sur|avec|que|qui|dont|est|sont|ce|cette|se|"
    r"où|entre|vers|chez|sans|sous|chaque|leur|leurs|"
    r"il|lo|gli|i|uno|una|di|del|dello|della|dei|degli|delle|da|dal|dalla|al|alla|nel|nella|con|su|sul|sulla|per|"
    r"tra|fra|e|o|ed|che|cui|è|sono|si|dove|verso|senza|ogni|"
    r"el|los|las|unos|unas|y|u|con|por|para|sin|sobre|es|son|su|sus|donde|hacia|cada|vs|etc))\.?$",
    re.I,
)


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in folded if not unicodedata.combining(c))


def _stem(word: str) -> str:
    """A word near enough to its singular to be looked for in a list, in four languages."""
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word[-1] in "saeio":
        return word[:-1]
    return word


_LEANING = frozenset(_LEANING_WORDS.split())
_LABEL_WORDS = frozenset(_stem(w) for w in _LABELS.split())
_NEVER_WORDS = frozenset(_stem(w) for w in _NEVER.split())
_HOW_MUCH_WORDS = frozenset(_stem(w) for w in _HOW_MUCH.split())
_LISTED = frozenset(f"{_LABELS} {_NEVER}".split())
# Words of a subject that, near their singular, look like one of the lists' in another language: a plane is no
# plan, "Curse of dimensionality" no course, "Control group" no "contrôle", "Class struggle" no "classe".
_ANOTHER_WORDS = (
    "class cone cones control controls curse libre libres mean plane planes program programs sale sales sense test "
    "tests unit units"
)
_ANOTHER = frozenset(_ANOTHER_WORDS.split())
_SMALL_WORDS = (
    "the an of to in on at by for with from and or as is are was were be this that these those it its "
    "le la les un une des du de et ou au aux en dans par pour sur avec que qui est sont ce cette ces se ne pas "
    "il lo gli uno una di del dello della dei degli delle da dal dalla al alla nel nella con su per tra fra ed "
    "che cui sono si non el los las unos unas por para sin sobre es son su sus no"
)
_SMALL = frozenset(_SMALL_WORDS.split())


def _words(text: str) -> list[str]:
    return _WORD.findall(text)


def _heavy(text: str) -> list[str]:
    parts = [w for word in _WORD.findall(_plain(text)) for w in re.split("['’]", word)]
    return [w for w in parts if len(w) > 2 and w not in _SMALL]


def heavy(text: str) -> list[str]:
    """The words of a text that carry its meaning, near their singular, in its order."""
    return [_stem(w) for w in _heavy(text)]


def _never(word: str) -> bool:
    return _stem(word) in _NEVER_WORDS and word not in _ANOTHER


def _label(word: str) -> bool:
    """A word that names nothing alone, whichever of the two lists it is in."""
    return _stem(word) in _LABEL_WORDS | _NEVER_WORDS and (word in _LISTED or word not in _ANOTHER)


def _clean(text: str) -> str:
    text = _HEAD.sub("", _BULLET.sub("", text))
    text = " ".join(re.sub(r"\*\*|__|==", "", text).split()).strip(" \t•▪◦●■➢►·|")
    return re.sub(r"^(.{6,60}?)\1+$", r"\1", text)  # "Test crossTest crossTest cross": a title and its shadow


def _whole(text: str) -> bool:
    """Whether a text stands on its own: not cut short, its brackets and quotes closed, words more than signs."""
    if not text or _CUT.search(text) or text[0] in ",;:.)]}»”=+/" or _LOOSE.search(text):
        return False
    if text.count("$") > 1 or len(_GLUED.findall(text)) > 1:  # a page would set "$…$" as a formula
        return False
    if any(text.count(a) != text.count(b) for a, b in ("()", "[]", "«»", "“”")):
        return False
    letters = len(_LETTERS.findall(text))
    return letters >= 0.6 * len(text.replace(" ", ""))


def _of_course(text: str) -> bool:
    return bool(_OF_COURSE.search(text) or _BOOK.search(text) or _MAIL.search(text))


def _says_little(word: str) -> bool:
    return _label(word) or _stem(word) in _HOW_MUCH_WORDS


def _names_nothing(text: str) -> bool:
    """Whether a name is only of the kind of thing that follows: "Main consequences", "Exp", "Note 2"."""
    meant = [w for w in _heavy(text) if _stem(w) not in _HOW_MUCH_WORDS]
    if not meant or _never(meant[0]) or all(_label(w) for w in meant):
        return True
    return len(meant) < 3 and _never(meant[-1])


# The one who speaks, in English; "I trattati di pace" are Italian's.
_I_SAY = re.compile(
    r"I(?:['’]|\s(?:am|was|have|had|will|would|can|could|think|want|know|did|do|said|see|mean|guess|hope)\b)"
)


def _leans(text: str) -> bool:
    """Whether a text begins as somebody speaking does, or on what was said before it."""
    first = _WORD.search(_plain(text))
    return first is None or bool(_I_SAY.match(text)) or re.split("['’]", first[0])[0] in _LEANING


# Words that stand for something said before: a sentence that begins with one says little alone.
_BACK_WORDS = (
    "this that these those it he she they we you and so but ce c cela ceci ca elle ils elles nous vous on je mais "
    "donc et questo questa questi queste quello quella esso essa essi esse cosi ma quindi dunque esto esta estos estas "
    "ese esa eso ello ellos pero entonces"
)
_BACK = frozenset(_BACK_WORDS.split())


def _points_back(text: str) -> bool:
    first = _WORD.search(_plain(text))
    return first is None or bool(_I_SAY.match(text)) or re.split("['’]", first[0])[0] in _BACK


# --------------------------------------------------------------------------------------------- #
# What a word means
# --------------------------------------------------------------------------------------------- #

_IS = re.compile(
    r"^.{2,70}?\s(?:is|are|est|sont|è|sono|es|son|désigne|ist|sind)\s+"
    r"(?:defined\sas\s|called\s|définie?s?\scomme\s)?",
    re.I,
)
_OPENS = re.compile(r"^(?:c'est|c’est|est|sont|is|are|è|sono|es|son|ce sont)\s+(?=\S)", re.I)
_BLOCK = re.compile(r"^(?:definition|theorem|définition|théorème|definizione|teorema|definición)\w*: ", re.I)


def _terms(text: str) -> list[Fact]:
    out = []
    for card in cardmaker.read("\n".join(_COUNTED.sub("", line) for line in text.split("\n"))):
        if card.kind not in ("term", "definition"):
            continue
        term, said = _clean(card.front), _clean(card.back)
        named = _BLOCK.match(term) if card.kind == "definition" else None
        if named is not None:
            term = term[named.end() :]
        elif card.kind == "definition":
            said = _IS.sub("", said, count=1)
        said = _OPENS.sub("", said).rstrip(" .;")
        words = _words(term)
        if not 1 <= len(words) <= TERM_WORDS or len(term) < 3 or not SAID[0] <= len(said) <= SAID[1]:
            continue
        if not term[0].isupper() or any(c.isdigit() for c in term) or term.endswith("?"):
            continue
        if len(words[0]) < 2 and words[0] != "I":  # "A:", "x: …"; "I sofisti" are Italian's
            continue
        if len(_words(said)) < 3 or said.endswith("?") or not _whole(said) or not _whole(term):
            continue
        if _CONTENTS.search(said) or _PUBLISHED.search(said) or re.fullmatch(r"[IVX]+", term):
            continue
        if re.match(r"\d+\s?:", said) or _SIGNS.search(term + said):  # a year and its event; a formula
            continue
        if _names_nothing(term) or _leans(term) or _points_back(said) or _of_course(said) or _of_course(term):
            continue
        if set(heavy(term)) <= set(heavy(said)) or all(_says_little(w) for w in _heavy(said)):
            continue  # the answer names what is asked, or says nothing
        out.append(Fact("term", term, (said[0].upper() + said[1:],)))
    return out


# --------------------------------------------------------------------------------------------- #
# When
# --------------------------------------------------------------------------------------------- #

_MONTHS = (
    r"(?:jan(?:uary|vier)?|feb(?:ruary|braio|rero)?|f[ée]v(?:rier)?|mar(?:ch|s|zo)?|a[pvb]r(?:il|ile)?|ma[iy]|mayo|maggio|"
    r"jun[ei]?o?|juin|giu(?:gno)?|jul(?:y|io)?|juil(?:let)?|lug(?:lio)?|aug(?:ust)?|ao[uû]t|ago(?:sto)?|"
    r"sep(?:t|tember|tembre|tiembre)?|sett(?:embre)?|o[ct]t(?:ober|obre|ubre)?|nov(?:ember|embre|iembre)?|"
    r"d[eéi]c(?:ember|embre|iembre)?|gen(?:naio)?|ene(?:ro)?|I{1,3}|IV|VI{0,3}|IX|XI{0,2})\.?"
)
_YEAR = re.compile(
    r"(?<![\d./,:$€£§-])(1\d{3}|20[0-2]\d)"
    r"(?![\d%°/]|[’']?s\b|[.,:]\d|\s?[-–—/]\s?\d|\s?[-–—]\s?:|\s?(?:€|\$|£|x\b|×|k?m\b|k?g\b|m²|mm|cm|nm|Hz|ans\b|ann[io]\b|years|euros?|francs|dollar))"
)
# What stands before a year, and not before a number of things.
_BEFORE_YEAR = re.compile(
    rf"(?:^|[\s(\[«“'’])(?:in|since|until|till|by|around|about|circa|ca?\.|before|after|between|during|early|late|"
    rf"mid|spring|summer|autumn|winter|year|of|"
    rf"en|depuis|d[èe]s|jusqu'en|vers|avant|apr[èe]s|entre|fin|d[ée]but|ann[ée]e|an|de|du|"
    rf"nel|nell|dal|dall|al|all|del|dell|fino|entro|verso|anno|primavera|estate|autunno|inverno|dopo|prima|il|l|"
    rf"desde|hasta|hacia|antes|despu[ée]s|a[ñn]o|el|{_MONTHS})['’]?\s*$",
    re.I,
)
_ROUND = re.compile(r"(?:^|\s)(?:of|de|di|del|du|il|el|by|about|circa|ca?\.)\s*$", re.I)
_ANY_NUMBER = re.compile(r"\d{3,}")
_WHEN_FIRST = re.compile(
    rf"^(?:(?:in|on|nel|en|il|le|el|l['’])\s*)?(?:(?:\d{{1,2}}(?:er|st|nd|rd|th|°|º)?\s+(?:de\s+|of\s+)?)?{_MONTHS},?\s+(?:de\s+)?)?"
    r"(?P<year>\d{4})\s*(?:[:–—-]|\s=\s|,)\s*(?P<what>.+)$",
    re.I,
)
_WHEN_LAST = re.compile(r"^(?P<what>[^():]{6,}?)\s*\((?P<year>\d{4})\)")
_A_MONTH = re.compile(rf"\b{_MONTHS}(?!\w)", re.I)


def _short(what: str) -> str:
    """An event in a few words: its first sentence, without what a bracket or a colon adds, if it is long."""
    what = what.strip(" .;,")
    for rule in (r"(?<=[^\W\d_]{2})\.\s.*$", r"\s\([^()]*\)$", r"\s?[:;]\s.*$", r"\s\(.*$"):
        if len(what) <= EVENT_MOST:
            break
        what = re.sub(rule, "", what).strip(" .;,")
    return what


def _a_year(said: str, m: re.Match[str]) -> bool:
    """Whether a number of four figures is a year where it stands, and not a course's, or so many cells."""
    before = said[: m.start()]
    if not YEARS[0] <= int(m[1]) <= YEARS[1]:
        return False
    if before.rstrip().endswith(("(", "[")) or not _LETTERS.search(before):
        return int(m[1]) % 100 != 0 or bool(_LETTERS.search(before))
    return bool(_BEFORE_YEAR.search(before)) and not (int(m[1]) % 100 == 0 and _ROUND.search(before))


def _lines(text: str) -> list[tuple[str, bool]]:
    """The lines of a text, and whether each ends where its author ended it: at a full stop, or as an item,
    a page's last line or the one before an item."""
    raw = text.split("\n")
    out = []
    for line, after in pairwise([*raw, ""]):
        if line.strip():
            ended = line.rstrip()[-1] in ".!?»”)" or not after.strip()
            out.append((line, ended or bool(_BULLET.match(line) and _BULLET.match(after))))
    return out


def _years(text: str) -> list[Fact]:
    out = []
    for line, ended in _lines(text):
        whole = _clean(line)
        parts = re.split(r"(?<=[.!?;])\s+(?=[A-ZÀ-ÖØ-Þ«“])", whole)
        for i, said in enumerate(parts if len(whole) > SENTENCE[1] else [whole]):
            said = said.strip()
            found = [m for m in _YEAR.finditer(said) if _a_year(said, m)]
            if len(found) != 1 or _of_course(said) or _points_back(said) or said[0] == "(":
                continue
            at, year = found[0], found[0][1]
            rest = said[: at.start()] + said[at.end() :]
            if _ANY_NUMBER.search(rest) or (int(year) >= NOW and _A_MONTH.search(rest)):
                continue  # a table, a second date, an amount; the days of an exam
            event = ""
            for rule in (_WHEN_FIRST, _WHEN_LAST):
                m = rule.match(said)
                if m is not None and m["year"] == year:
                    said_of = m["what"]
                    if rule is _WHEN_LAST:  # "…; the League of Nations (1919)": the last thing named
                        said_of = said_of.rsplit("; ", 1)[-1]
                    what = _short(said_of)
                    if what[:1].isdigit():
                        break
                    if (
                        len(_words(what)) >= 2
                        and len(what) <= EVENT_MOST
                        and _whole(what)
                        and not _leans(what)
                    ):
                        event = what[0].upper() + what[1:]
                    break
            last = i + 1 == len(parts)
            if not event and ((last and not ended) or not SENTENCE[0] <= len(said) <= SENTENCE[1]):
                continue
            if (
                not _whole(said.rstrip("."))
                or len(_words(rest)) < 3
                or said.endswith("?")
                or _SIGNS.search(rest)
            ):
                continue
            if at.start() == 0 and re.match(r"\s*(?:,|:?\s*\d)", rest):  # a sentence's end; a bare amount
                continue
            out.append(Fact("year", said[: at.start()] + GAP + said[at.end() :], (year,), event))
    return out


# --------------------------------------------------------------------------------------------- #
# What stands under a title
# --------------------------------------------------------------------------------------------- #


def _a_title(line: str) -> str:
    title = _COUNTED.sub("", _clean(line)).rstrip(" :.")
    if _BULLET.match(line) and not _COUNTED.match(line):
        return ""
    if (
        not 1 <= len(_words(title)) <= 10
        or not 5 <= len(title) <= 80
        or title.endswith(("?", "!"))
        or not _whole(title)
    ):
        return ""
    if not (title[0].isupper() or title[0] in "«“¿") or _names_nothing(title) or _of_course(title):
        return ""
    if _points_back(title) or _plain(title).split()[0] in ("what", "therefore", "hence", "thus", "however"):
        return ""
    return title


def _choices(points: Sequence[str]) -> bool:
    """Whether points are the answers to choose from of a question, one right: "an electric force and no
    torque", "a torque and no electric force", all in the same words."""
    said = Counter(frozenset(heavy(x)) for x in points)
    return any(n > 1 and len(words) > 1 for words, n in said.items())


def _groups(text: str) -> list[Fact]:
    """Each title with the points under it, where it stands at the top of its page or is marked as one: in the
    middle of a page the points may be another title's, for some slides are read with the points first and
    their title after."""
    raw = text.split("\n")
    times = Counter(_plain(_clean(line)) for line in raw if line.strip())
    found, i = [], 0
    while i < len(raw):
        line = raw[i]
        above = next((x for x in reversed(raw[max(0, i - 1) : i])), "")
        top = not above.strip() or bool(_HEAD.match(line)) or line.rstrip().endswith(":")
        top = top or times[_plain(_clean(above))] > 2  # under the page's running head
        title = _a_title(line) if line.strip() and top else ""
        items: list[str] = []
        j = i + 1
        while j < len(raw) and _BULLET.match(raw[j]):
            items.append(_clean(raw[j]).rstrip(" .;,"))
            j += 1
        if title and items:
            found.append((title, items))
        i = max(j, i + 1) if items else i + 1
    # An item under several titles is the page's own, not one title's.
    many = Counter(_plain(x) for _t, items in found for x in set(items))
    out = []
    for title, items in found:
        good = [
            x
            for x in dict.fromkeys(items)
            if ITEM[0] <= len(x) <= ITEM[1]
            and many[_plain(x)] == 1
            and _whole(x)
            and not x.endswith("?")
            and not _of_course(x)
            and not (_names_nothing(x) or _points_back(x) or _SIGNS.search(x))
        ]
        if _choices(good):
            continue
        if len(good) >= ITEMS[0] and len(items) <= ITEMS[1] and len(good) * 4 >= len(items) * 3:
            out.append(Fact("group", title, tuple(good)))
    return out


# --------------------------------------------------------------------------------------------- #


def _broken(text: str) -> re.Pattern[str] | None:
    """The words a font has broken: "producOvo", "alternaZvas". A capital inside many words of a text is a
    ligature lost; one inside a few is a name's ("ImageNet")."""
    inside: dict[str, set[str]] = {}
    for word in re.findall(r"\w*[a-zà-ÿ][A-Z][a-zà-ÿ]\w*", text):
        for c in re.findall(r"(?<=[a-zà-ÿ])[A-Z](?=[a-zà-ÿ])", word):
            inside.setdefault(c, set()).add(word)
    lost = "".join(c for c, some in inside.items() if len(some) > 3)
    return re.compile(rf"[a-zà-ÿ][{lost}][a-zà-ÿ]|\b[{lost}][a-zà-ÿ]?[{lost}]") if lost else None


def read(text: str) -> list[Fact]:
    """The facts of a lecture's text, each once, in its order, kind by kind."""
    out: list[Fact] = []
    text = re.sub(
        r"[\uE000-\uF8FF\u200B-\u200F\uFEFF\u00AD]", "", _MARKS.sub("- ", text)
    )  # signs nobody sees
    broken = _broken(text)
    for found in (_terms(text), _years(text), _groups(text)):
        # The same term with two meanings, the same title on two slides: neither has one answer.
        times = Counter(_plain(f.key) for f in found)
        once = [
            f
            for f in {_plain(f.key): f for f in reversed(found)}.values()
            if times[_plain(f.key)] == 1 or f.kind == "year"
        ][::-1]
        if broken is not None:
            once = [f for f in once if not broken.search(" ".join((f.key, *f.said)))]
        step = max(1.0, len(once) / MOST)
        out += [once[int(k * step)] for k in range(min(len(once), MOST))]
    return out


def again(facts: Iterable[Fact], text: str) -> list[Fact]:
    """Those that other rules found and these would too, each read once more from its own words; but not one
    that stands in `text`, the first pages of its file, which these have read for themselves."""
    there = " ".join(text.split())
    out: list[Fact] = []
    for fact in facts:
        if max(fact.key.split(GAP), key=len) in there:
            continue
        if fact.kind == "group":
            words = "\n- ".join((fact.key, *fact.said))
        else:
            words = (
                fact.key.replace(GAP, fact.said[0]) if fact.kind == "year" else f"{fact.key}: {fact.said[0]}"
            )
        out += [f for f in read(words) if f.kind == fact.kind]
    return out


def pack(facts: Iterable[Fact]) -> list[list]:
    """Facts as plain lists, to be kept as JSON."""
    return [[f.kind, f.key, list(f.said), f.event] for f in facts]


def unpack(kept: Iterable[Sequence]) -> list[Fact]:
    return [Fact(str(k), str(key), tuple(str(x) for x in said), str(event)) for k, key, said, event in kept]
