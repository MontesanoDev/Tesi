"""v7: how a card is worded. The question in plain Italian, the FORM clause with its blanks.

Nothing here decides or writes anything, and nothing depends on one FORM: a question is worded
from the kind of datum its slot asks for, a clause from the slots the catalog found in it.
"""

import re

BLANK = "____"
_MARKER = re.compile(r"\[\[([^\]]*)\]\]")
_PRINTED = re.compile(r"_{3,}|\.{4,}|…{2,}")
_BOX = re.compile(r"[☐☑☒]")
_AROUND = re.compile(r"(?:_{2,}|\.{4,}|…{2,})?[ \t]*\0[ \t]*(?:_{2,}|\.{4,}|…{2,})?")
_ANY_BLANK = re.compile(r"\0|" + _PRINTED.pattern)

SIGNER = "Chi firma la domanda?"
DECLARATION = "Autorizzi questa dichiarazione?"
GENERIC = "Che cosa scrivo nello spazio evidenziato?"

# What a slot asks for, from the words printed beside it: (words, question). The first that
# matches wins, so the narrower datum comes before the one it contains.
_DATA = [(re.compile(words, re.I), question) for words, question in (
    (r"\bpec\b|posta\s+(?:elettronica\s+)?certificata", "Qual è l'indirizzo PEC{of}?"),
    (r"\be-?\s?mail\b|posta\s+elettronica", "Qual è l'indirizzo e-mail{of}?"),
    (r"\b(?:telefon\w*|cellular\w*|tel\b|cell\b)", "Qual è il numero di telefono{of}?"),
    (r"\bfax\b", "Qual è il numero di fax{of}?"),
    (r"(?:codice\s+fiscale|\bc\.?\s?f\b).*(?:partita\s+iva|\bp\.?\s?iva\b)",
     "Quali sono codice fiscale e partita IVA{of}?"),
    (r"partita\s+iva|\bp\.?\s?iva\b", "Qual è la partita IVA{of}?"),
    (r"codice\s+fiscale|\bc\.\s?f\b", "Qual è il codice fiscale{of}?"),
    (r"\binail\b", "Qual è la posizione INAIL{of}?"),
    (r"\binps\b", "Qual è la posizione INPS{of}?"),
    (r"\binarcassa\b|\bcassa\s+(?:di\s+)?previdenz", "Qual è la posizione alla cassa di "
     "previdenza{of}?"),
    (r"denominazione|ragione\s+sociale", "Come si chiama il soggetto indicato qui?"),
    (r"\bnat[oai](?:/[ao])?\s+a\b|(?:luogo|comune)\s+di\s+nascita", "Dove è nata questa persona?"),
    (r"\bnat[oai](?:/[ao])?\s+il\b|data\s+di\s+nascita", "Quando è nata questa persona?"),
    (r"\bresiden", "Dove risiede questa persona?"),
    (r"\bsede\b", "Dove si trova la sede?"),
    (r"\bcap\b|codice\s+(?:di\s+avviamento\s+)?postale", "Qual è il CAP?"),
    (r"\bcivico\b", "Qual è il numero civico?"),
    (r"^\s*(?:via|viale|piazza|indirizzo)\b|\b(?:in|alla)\s+via\b", "Qual è l'indirizzo?"),
    (r"\bprov(?:incia|\.)", "Qual è la provincia?"),
    (r"\bcomune\b|\bcittà\b", "Qual è il comune?"),
    (r"\b(?:albo|ordine|collegio|iscri\w+|registro|r\.?e\.?a\.?)\b",
     "Quale iscrizione devo indicare?"),
    (r"\b(?:qualità|qualifica|carica|ruolo|funzione)\b", "Con quale ruolo?"),
    (r"titolo\s+di\s+studio|\blaure", "Qual è il titolo di studio?"),
    (r"\b(?:importo|fatturato|euro|€)", "Quale importo devo indicare?"),
)]

_DESIGNATED = {
    "Professionisti esecutori": "Chi eseguirà la prestazione, se ricevete l'incarico?",
    "Professionista incaricato dell'integrazione":
        "Chi si occuperà dell'integrazione delle prestazioni?"}


def value_question(label, *, owner="", place=None, dated=False):
    """The question of a text slot: what is needed, never the label of the FORM."""
    if place == "place_date":
        return "Dove e quando firmi?"
    if place == "date":
        return "Con quale data firmi?"
    if place == "place":
        return "Dove firmi?"
    for words, question in _DATA:
        if words.search(label or ""):
            return question.format(of=owner)
    return "Quale data devo indicare?" if dated else GENERIC


def designation_question(role):
    return _DESIGNATED.get(role, "Chi indichi per questo incarico?")


def printed(text):
    """FORM text as one line, every blank a `____` and no empty box."""
    text = _PRINTED.sub(f" {BLANK} ", _BOX.sub(" ", str(text or "")))
    text = re.sub(rf"{BLANK}(?:\s*{BLANK})+", BLANK, text)
    return re.sub(r"\s+([,;:.)])", r"\1", " ".join(text.split())).strip()


def lines(text):
    """The same, keeping the lines of a table or of a list apart."""
    return "\n".join(line for part in str(text or "").split("\n") if (line := printed(part)))


def clause(marked, candidates, wanted=()):
    """(text, [index of each blank the question is about]) of FORM text with `[[slot]]` markers.

    A slot the catalog found is a blank even where the FORM prints only spaces: without it two
    labels would run together. The indexes count the `____` of the text, in order."""
    slots = []

    def slot(match):
        if candidates.get(match[1], {}).get("type") == "checkbox":
            return " "
        slots.append(match[1])
        return "\0"

    text = _MARKER.sub(slot, _BOX.sub(" ", str(marked or "")))
    text = _AROUND.sub("\0", text)  # Underscores printed around a slot are that slot.
    blanks, following = [], iter(slots)
    for match in _ANY_BLANK.finditer(text):
        blanks.append(next(following) if match[0] == "\0" else None)
    text = _ANY_BLANK.sub(f" {BLANK} ", text)
    text = "\n".join(re.sub(r"\s+([,;:.)])", r"\1", " ".join(line.split()))
                     for line in text.split("\n") if line.strip())
    return text, [i for i, cid in enumerate(blanks) if cid in set(wanted)]


def after(text, about, *, own_line=False):
    """A slot printed away from its clause, a cell or a line below it: shown at its end."""
    return f"{text}{chr(10) if own_line else ' '}{BLANK}".strip(), [*about, text.count(BLANK)]
