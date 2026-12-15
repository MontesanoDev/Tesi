"""Schede persona nelle fonti: attributi e ruoli attribuiti a una persona nominata (ADR-22, v6).

Un blocco delle fonti che nomina una persona e ne elenca gli attributi produce fatti attribuiti a
quella persona, qualunque sia la forma del blocco:
- una sezione il cui titolo è il nome (con o senza titolo professionale e qualificativo);
- un nome in grassetto o in testa a un elenco, seguito da righe «etichetta: valore»;
- una riga di tabella con una colonna del nominativo;
- una frase in prosa («X, nato a … il …, residente in …, C.F. …»).

Le etichette si riconoscono dal vocabolario degli attributi personali, con o senza qualificativi
(«codice fiscale», «codice fiscale personale (provvisorio)»…): l'etichetta deve iniziare con un
attributo noto e il resto non deve nominare un altro soggetto (società, sede, impresa…). I valori
sono controllati per tipo (codice fiscale personale, data, numero d'iscrizione); un valore
mancante («non disponibile», «n.d.») non è un valore.

I ruoli si riconoscono dal vocabolario di dominio dei soggetti di un operatore economico
(D.Lgs. 36/2023), mai da un modulo o da un formato di fonte. Un ruolo vale alla data di
riferimento solo se è iniziato, non è terminato, non è cessato né incerto.

Identità: le schede dello stesso nome si uniscono solo nello stesso documento o con una chiave
personale comune (codice fiscale, oppure ordine e numero d'iscrizione). Due codici fiscali
diversi per un nome, o un codice fiscale per due nomi, rendono la persona ambigua.
"""

import re
import unicodedata
from copy import deepcopy
from datetime import UTC, date, datetime

MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
          "settembre", "ottobre", "novembre", "dicembre")
_DATE = (r"\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}°?\s+(?:"
         + "|".join(MONTHS) + r")\s+\d{4}")

# Titoli professionali e di cortesia: sintassi del nome, mai una qualifica dedotta.
HONORIFIC = (r"(?:ing|arch|geom|dott|dott\.ssa|dr|dr\.ssa|avv|prof|prof\.ssa|sig|sig\.ra|"
             r"rag|per\.\s?ind|p\.\s?i|geol|agr|ingg)\.")

# Attributi personali: chiave → etichette (prefissi di parole). Vocabolario di dominio.
ATTRIBUTES = {
    "full": ("nome e cognome", "nominativo completo", "nominativo", "cognome e nome",
             "persona", "professionista"),
    "first": ("nome",),
    "last": ("cognome",),
    "birth": ("luogo di nascita", "comune di nascita", "nato a", "nata a", "nato/a a"),
    "date": ("data di nascita", "nato il", "nata il", "nato/a il"),
    "birth_place_date": ("luogo e data di nascita", "data e luogo di nascita"),
    "cf": ("codice fiscale", "c.f.", "cf", "cod. fisc.", "cod. fiscale"),
    "residence": ("comune di residenza", "luogo di residenza", "città di residenza",
                  "residente in", "residente a", "residenza"),
    "address": ("indirizzo di residenza", "via di residenza", "indirizzo"),
    "qualification": ("qualifica professionale", "qualifica", "titolo professionale",
                      "professione"),
    "order": ("ordine professionale", "ordine/collegio professionale", "ordine/collegio",
              "collegio professionale", "albo professionale", "ordine", "collegio", "albo"),
    "section": ("sezione dell'albo", "sezione albo", "sezione"),
    "order_province": ("provincia dell'ordine", "provincia dell'albo", "provincia albo",
                       "provincia di iscrizione", "provincia"),
    "registration_date": ("data di iscrizione", "data iscrizione", "iscrizione dal",
                          "iscritto dal", "iscritta dal"),
    "number": ("numero di iscrizione", "numero iscrizione", "n. iscrizione", "n. di iscrizione",
               "numero d'iscrizione", "iscrizione n.", "iscrizione n", "iscrizione numero",
               "matricola", "n."),
    "role": ("ruolo", "carica", "incarico", "funzione", "qualità"),
}
# Un qualificativo con uno di questi termini sposta l'etichetta su un altro soggetto/attributo.
_OTHER_SUBJECT = re.compile(
    r"\b(?:societ\w*|impres\w*|aziend\w*|ditta|operatore|ente|studio|sede|consorzio|"
    r"raggruppamento|partita|p\.?\s?iva|legale\s+rappresentante|amministrator\w*|"
    r"nascita|residenza|domicilio|abilitazione|settore|scadenza|rilascio)\b")
_MISSING = re.compile(
    r"^\s*(?:non\s+(?:disponibil\w*|documentat\w*|indicat\w*|presente|present\w*|noto|nota|"
    r"comunicat\w*|fornit\w*|previst\w*|applicabil\w*)|n\.?\s?d\.?|n\.?\s?a\.?|nessun\w*|"
    r"assente|da\s+(?:definire|indicare|comunicare|verificare)|[-–—/?]+|)\s*\.?\s*$", re.I)
_PERSONAL_CF = re.compile(
    r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]")

# Ruoli dei soggetti dell'operatore economico (D.Lgs. 36/2023, artt. 66 e 94): chiave → forme.
ROLES = {
    "legale_rappresentante": ("legale rappresentante", "rappresentante legale",
                              "legali rappresentanti", "rappresentanti legali"),
    "amministratore_unico": ("amministratore unico",),
    "amministratore_delegato": ("amministratore delegato", "amministratori delegati"),
    "presidente_cda": ("presidente del consiglio di amministrazione", "presidente del cda"),
    "amministratore": ("amministratore", "amministratori", "consigliere di amministrazione",
                       "consiglieri di amministrazione", "membro del consiglio di amministrazione"),
    "direttore_tecnico": ("direttore tecnico", "direttori tecnici", "direttrice tecnica"),
    "responsabile_progettazione": ("responsabile della progettazione",
                                   "responsabili della progettazione",
                                   "responsabile progettazione"),
    "responsabile_integrazione": ("responsabile dell'integrazione",
                                  "incaricato dell'integrazione"),
    "socio_unico": ("socio unico",),
    "socio_maggioranza": ("socio di maggioranza",),
    "socio_accomandatario": ("socio accomandatario", "soci accomandatari"),
    "socio": ("socio", "soci", "socia", "socie"),
    "procuratore": ("procuratore speciale", "procuratore generale", "procuratore",
                    "procuratori", "institore"),
    "titolare": ("titolare",),
    "presidente": ("presidente",),
    "giovane_professionista": ("giovane professionista",),
    "coordinatore_sicurezza": ("coordinatore della sicurezza",),
}
# Le cariche che danno la firma per l'operatore: servono solo a scegliere fra più ruoli validi.
REPRESENTATION = {"legale_rappresentante", "amministratore_unico", "amministratore_delegato",
                  "presidente_cda", "procuratore", "titolare"}
_IMPLIED = {"amministratore_unico": "amministratore", "amministratore_delegato": "amministratore",
            "presidente_cda": "amministratore", "socio_unico": "socio",
            "socio_maggioranza": "socio", "socio_accomandatario": "socio"}

_CEASED = re.compile(r"\b(?:cessa\w*|revoc\w*|dimess\w*|dimission\w*|decadut\w*|decadenza|"
                     r"scadut\w*|sospes\w*|uscente|ex|già|precedente|sostituit\w*)\b")
_UNCERTAIN = re.compile(r"\b(?:forse|presunt\w*|probabil\w*|ipotetic\w*|potenzial\w*|"
                        r"eventual\w*|futur\w*|subentrer\w*|nominand\w*|designand\w*|"
                        r"in\s+attesa|in\s+corso\s+di\s+nomina|da\s+(?:nominare|confermare|"
                        r"verificare|definire))\b")
# Una frase che nega un'equivalenza o un'implicazione limita l'inferenza, non nega il ruolo.
_NON_EQUIVALENCE = re.compile(
    r"\bnon\s+(?:equival\w*|corrispond\w*|coincid\w*|implic\w*|comport\w*|costituisc\w*|"
    r"sostituisc\w*|attribuisc\w*|conferisc\w*)\b")
# La negazione nega il ruolo solo se lo regge: «non è (più) direttore tecnico», «non ricopre la
# carica», «non più in carica». «Non è documentata dalla visura» non nega il ruolo.
_DENIAL = re.compile(r"\bnon\s+(?:è|e'|sarà|era|risulta|ricopre|riveste|svolge|esercita|ha)\s+"
                     r"(?:più\s+)?(?:(?:il|la|lo|l'|un|una|alcun\w*)\s+)?(?:ruolo|carica|"
                     r"incarico|funzione|{roles})\b|\bnon\s+(?:è\s+)?più\s+in\s+carica\b|"
                     r"\bnon\s+(?:ricopr\w*|rivest\w*)\b")
_DENIAL = re.compile(_DENIAL.pattern.replace("{roles}", "|".join(
    re.escape(f) for fs in ROLES.values() for f in sorted(fs, key=len, reverse=True))))
_ROLE_TOPIC = re.compile(r"\b(?:ruolo|carica|incaric\w*|funzion\w*|nomina)\b")



def text(value):
    """Confronto: NFC, minuscole, spazi compressi, enfasi markdown rimossa."""
    value = unicodedata.normalize("NFC", str(value)).replace("’", "'").replace("`", "")
    value = re.sub(r"\*\*|__|(?<!\w)[*_](?=\w)|(?<=\w)[*_](?!\w)", "", value)
    return " ".join(value.casefold().split())


def name_key(value):
    """Nome per il confronto: senza titoli, punteggiatura finale e maiuscole."""
    value = text(value).strip(" .,:;")
    value = re.sub(r"^(?:" + HONORIFIC + r"\s*){1,2}", "", value)
    return " ".join(value.split())


def parse_date(value):
    value = text(value).strip(" .,;")
    numeric = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", value)
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
    words = re.fullmatch(r"(\d{1,2})°?\s+(" + "|".join(MONTHS) + r")\s+(\d{4})", value)
    try:
        if numeric:
            return date(int(numeric[3]), int(numeric[2]), int(numeric[1]))
        if iso:
            return date(*map(int, iso.groups()))
        if words:
            return date(int(words[3]), MONTHS.index(words[2]) + 1, int(words[1]))
    except ValueError:
        return None
    return None


def attribute_of(label):
    """La chiave dell'attributo personale di un'etichetta, o None.

    L'etichetta inizia con un attributo del vocabolario (il più lungo); le parole che seguono
    sono qualificativi ammessi solo se non nominano un altro soggetto o un altro attributo.
    """
    label = text(label).strip(" :.-–—*")
    label = re.sub(r"\s*\([^)]*\)", "", label).strip()  # «(provvisorio)», «(se diverso)»
    best = None
    for key, forms in ATTRIBUTES.items():
        for form in forms:
            if (label == form or label.startswith(form + " ")) and (
                    best is None or len(form) > len(best[1])):
                best = (key, form)
    if best is None:
        return None
    rest = label[len(best[1]):]
    if best[0] in {"birth", "date", "birth_place_date", "residence", "address"}:
        rest = re.sub(r"\b(?:nascita|residenza)\b", "", rest)
    if best[0] != "role" and _OTHER_SUBJECT.search(rest) or (
            best[0] in {"first", "last"} and rest.strip()):
        return None
    if best[1] == "n." and rest.strip():
        return None
    return best[0]


def clean_value(key, raw):
    """Valore tipizzato o None: niente segnaposto, niente valori di un altro tipo."""
    value = re.sub(r"\*\*|__", "", raw).strip().rstrip(".;,").strip()
    if not value or _MISSING.match(value) or _UNCERTAIN.search(text(value)):
        return None
    if key == "cf":
        found = _PERSONAL_CF.fullmatch(value.upper().replace(" ", ""))
        return value if found and value == value.upper() else None
    if key in {"date", "registration_date"}:
        return value if parse_date(value) else None
    if key == "number":
        return value if re.search(r"\d", value) and len(value) <= 20 else None
    if key in {"section", "order_province"}:
        return value if len(value) <= 40 else None
    if len(value) > 160:
        return None
    return value


def roles_in(value):
    """[(chiave, forma letterale, inizio, fine)] dei ruoli di dominio, i più lunghi prima."""
    found, taken = [], []
    plain = unicodedata.normalize("NFC", value).replace("’", "'")
    low = plain.casefold()
    forms = sorted(((k, f) for k, fs in ROLES.items() for f in fs), key=lambda kf: -len(kf[1]))
    for key, form in forms:
        for match in re.finditer(r"(?<!\w)" + re.escape(form) + r"(?!\w)", low):
            if any(match.start() < end and start < match.end() for start, end in taken):
                continue
            taken.append((match.start(), match.end()))
            found.append((key, plain[match.start():match.end()], match.start(), match.end()))
    return sorted(found, key=lambda item: item[2])


def canonical_roles(value):
    keys = {key for key, *_ in roles_in(value)}
    return keys | {_IMPLIED[k] for k in keys if k in _IMPLIED}


def same_role(first, second):
    """Due etichette di ruolo con lo stesso ruolo di dominio (es. legale/rappresentante legale)."""
    a, b = canonical_roles(first), canonical_roles(second)
    return bool(a and a == b)


def _bound(value, kind):
    """A role date; a bare year starts on 1 January and ends on 31 December."""
    if re.fullmatch(r"\d{4}", value.strip()):
        year = int(value)
        return date(year, 12, 31) if kind == "end" else date(year, 1, 1)
    return parse_date(value)


def _role_record(role_text, quote, chunk, context=""):
    """Un'asserzione di ruolo con date e stato; il contesto (titolo di tabella) dà la data."""
    role_text = re.sub(r"^\s*#{1,6}\s+|^\s*(?:\d+[.)]\s*)+", "", re.sub(r"\*\*|__", "", role_text))
    role_text = re.sub(r"^\s*(?:\d+[.)]\s*)+", "", role_text)
    low = text(role_text)
    keys = canonical_roles(role_text)
    if not keys:
        return None
    start = re.search(r"\b(?:dal|dall'|a decorrere dal|con decorrenza(?: dal)?|a partire dal|"
                      r"in carica dal|nominat\w* il|nominat\w* nel)\s*(" + _DATE + r"|\d{4}\b)",
                      low)
    end = re.search(r"\b(?:fino al|sino al|cessat\w*(?: dalla carica)?(?: il| in data| nel)|"
                    r"dimess\w* il|revocat\w* il|scadut\w* il|decadut\w* il)\s*(" + _DATE
                    + r"|\d{4}\b)", low)
    if not end and start:
        end = re.match(r"\s*(?:al|e fino al)\s+(" + _DATE + r"|\d{4}\b)", low[start.end():])
    as_of = re.search(r"\b(?:al|alla data del|aggiornat\w* al)\s*(" + _DATE + r")",
                      text(context))
    stripped = _NON_EQUIVALENCE.sub(" ", low)
    status = "active"
    if _UNCERTAIN.search(stripped):
        status = "uncertain"
    if _CEASED.search(stripped) or _DENIAL.search(stripped):
        status = "ceased"
    when = {k: _bound(m[1], k).isoformat() if m and _bound(m[1], k) else None
            for k, m in (("start", start), ("end", end), ("as_of", as_of))}
    return {"text": role_text.strip(), "roles": sorted(keys), "quote": quote, "chunk_id": chunk,
            **when, "status": status}


def role_valid(role, reference):
    """Il ruolo vale alla data: attivo, iniziato, non terminato. Una fotografia datata vale
    solo per date non anteriori a quella fotografia."""
    if role["status"] != "active":
        return False
    if role["start"] and date.fromisoformat(role["start"]) > reference:
        return False
    if role["end"] and date.fromisoformat(role["end"]) < reference:
        return False
    return not (role["as_of"] and date.fromisoformat(role["as_of"]) > reference)


_NAME_WORD = r"(?:[A-ZÀ-Ý][a-zà-ÿ'’]+(?:-[A-ZÀ-Ý][a-zà-ÿ'’]+)?|[A-ZÀ-Ý]{2,}(?:-[A-ZÀ-Ý]{2,})?)"
_PARTICLE = r"(?:de|di|da|del|della|dei|degli|d'|van|von|la|lo|le|dal|dalla|mc)"
_HONORIFIC_CI = "(?i:" + HONORIFIC[3:]
PERSON_NAME = re.compile(
    r"(?:" + _HONORIFIC_CI + r"\s*){0,2}" + _NAME_WORD
    + r"(?:\s+(?:" + _PARTICLE + r"\s+)?" + _NAME_WORD + r"){1,3}")
# Parole di un titolo di sezione o di documento: mai un nome di persona.
_NOT_NAME = {"dati", "generali", "sede", "sedi", "anagrafica", "anagrafiche", "informazioni",
             "scheda", "schede", "elenco", "profilo", "profili", "organi", "sociali", "soci",
             "contatti", "riferimenti", "documenti", "note", "sezione", "capitolo", "allegato",
             "tabella", "requisiti", "iscrizione", "iscrizioni", "curriculum", "esperienze",
             "titolo", "titoli", "servizi", "attività", "struttura", "organigramma", "personale",
             "tecnici", "persone", "compagine", "societaria", "assetto", "governance", "storia",
             "premessa", "introduzione", "indice", "fonti", "scenario", "dichiarazioni",
             "modulo", "domanda", "avviso", "gara", "appalto", "progetto", "progetti",
             "certificazioni", "qualità", "sicurezza", "ambiente", "contratti", "fatturato",
             "lavori", "opere", "incarichi", "nota", "riepilogo", "sintesi", "parte", "punto"}
_COMPANY = re.compile(r"\b(?:s\.?\s?r\.?\s?l|s\.?\s?p\.?\s?a|s\.?\s?a\.?\s?s|s\.?\s?n\.?\s?c|"
                      r"società|studio|consorzio|cooperativa|associazione|ente|comune|"
                      r"provincia|regione|ministero|ordine|collegio|ufficio|servizi|ingegneria|"
                      r"engineering|group|gruppo|srl|spa)\b", re.I)


def person_name(value):
    """Il nome di persona scritto in value (con titolo), o None."""
    value = re.sub(r"\*\*|__", "", value).strip(" .,:;-–—#")
    match = PERSON_NAME.fullmatch(value)
    if (not match or _COMPANY.search(value) or roles_in(value)
            or set(name_key(value).split()) & _NOT_NAME):
        return None
    return value


def _split_title(title):
    """«Ing. Nome Cognome - qualificativo» → (nome, qualificativo)."""
    title = re.sub(r"^\s*(?:\d+[.)]\s*)+", "", re.sub(r"\*\*|__", "", title)).strip()
    parts = re.split(r"\s+[-–—]\s+|\s*:\s+|\s*\(\s*", title, maxsplit=1)
    name = person_name(parts[0])
    return (name, parts[1].rstrip(") ") if len(parts) > 1 else "") if name else (None, "")


def _labelled(line):
    """«- **Etichetta:** valore», «Etichetta: valore», «* Etichetta — valore»."""
    match = re.fullmatch(r"\s*(?:[-*•+]|\d+[.)])?\s*(?:\*\*|__)?([^:*_\n|]{2,80}?)(?:\*\*|__)?"
                         r"\s*(?::|\s[-–—]\s)\s*(?:\*\*|__)?(.+?)\s*", line)
    return (match[1], match[2]) if match else None


_PROSE = {
    "birth": r"\bnat[oa]\s+a\s+(" + _NAME_WORD + r"(?:\s+" + _NAME_WORD
             + r"){0,2}(?:\s*\([A-Z]{2}\))?)",
    "date": r"\bnat[oa]\b[^.;\n]{0,60}?\bil\s+(" + _DATE + r")",
    "residence": r"\bresident[ei]\s+(?:a|in)\s+(" + _NAME_WORD + r"(?:\s+" + _NAME_WORD
                 + r"){0,2}(?:\s*\([A-Z]{2}\))?)",
    "address": r"\b((?:[Vv]ia|[Vv]iale|[Cc]orso|[Pp]iazza|[Ll]argo|[Vv]icolo|[Ss]trada)\s+"
               r"[^,;\n]{2,60}?)(?=\s*(?:,|;|$|\.\s|\s+C\.\s?F\.|\s+codice))",
    "cf": r"\b(?:[Cc]\.\s?[Ff]\.|[Cc]odice [Ff]iscale)\s*(?::|n\.)?\s*([A-Z0-9]{16})\b",
}


def _prose_attributes(sentence):
    found = {}
    for key, pattern in _PROSE.items():
        values = {m[1].strip() for m in re.finditer(pattern, sentence)}
        if len(values) == 1:
            value = clean_value(key, next(iter(values)))
            if value:
                found[key] = value
    return found


def _new_card(name, source, header):
    return {"name": name, "key": name_key(name), "chunk_id": source.get("chunk_id"),
            "file_id": source.get("file_id"), "header": header, "attributes": {}, "roles": [],
            "lines": [header], "conflicts": set()}


def _put(card, key, value, quote):
    if key == "birth_place_date":
        return
    old = card["attributes"].get(key)
    if old and not same_value(key, old["value"], value):
        card["conflicts"].add(key)
    elif not old:
        card["attributes"][key] = {"value": value, "quote": quote}


def same_value(key, first, second):
    if text(first) == text(second):
        return True
    if key in {"date", "registration_date"}:
        return bool(parse_date(first)) and parse_date(first) == parse_date(second)
    return False


def _section_cards(source):
    lines = source["content"].splitlines()
    cards, index = [], 0
    while index < len(lines):
        line = lines[index]
        heading = re.fullmatch(r"\s*(#{1,6})\s+(.+?)\s*#*\s*", line)
        bold = re.fullmatch(r"\s*(?:[-*•]\s+)?(?:\*\*|__)(.+?)(?:\*\*|__)\s*:?\s*", line)
        title = heading[2] if heading else bold[1] if bold else None
        name, qualifier = _split_title(title) if title else (None, "")
        labelled_title = False
        if not name and (pair := _labelled(line)) and not attribute_of(pair[0]) and not roles_in(
                pair[0]) and (found := person_name(pair[1])) and index + 1 < len(lines) and (
                following := _labelled(lines[index + 1])) and attribute_of(following[0]):
            # «Scheda: Nome Cognome» and labelled lines below it, up to a blank line.
            name, qualifier, labelled_title = found, "", True
        if not name:
            index += 1
            continue
        card = _new_card(name, source, line.strip())
        if qualifier and (role := _role_record(qualifier, line.strip(), source.get("chunk_id"))):
            card["roles"].append(role)
        end = index + 1
        while end < len(lines):
            item = lines[end]
            if re.match(r"\s*#{1,6}\s+", item) or (not heading and re.fullmatch(
                    r"\s*(?:[-*•]\s+)?(?:\*\*|__)[^*_]+(?:\*\*|__)\s*:?\s*", item)) or (
                    labelled_title and not item.strip()):
                break
            card["lines"].append(item)
            pair = _labelled(item)
            key = attribute_of(pair[0]) if pair else None
            if key == "role":
                role = _role_record(pair[1], item.strip(), source.get("chunk_id"))
                if role:
                    card["roles"].append(role)
            elif key == "birth_place_date":
                # «Pisa, 21/07/1988» or «Pisa il 21/07/1988»: place, then date.
                split = re.fullmatch(r"(.+?)\s*(?:,|\bil\b)\s*(" + _DATE + r")\.?\s*",
                                     pair[1].strip())
                found = ({"birth": split[1].strip(), "date": split[2]} if split
                         else _prose_attributes("nato a " + pair[1]))
                for prose_key, value in found.items():
                    if value := clean_value(prose_key, value):
                        _put(card, prose_key, value, item.strip())
            elif key:
                value = clean_value(key, pair[1])
                if value:
                    _put(card, key, value, item.strip())
            elif item.strip():
                for prose_key, value in _prose_attributes(item).items():
                    _put(card, prose_key, value, item.strip())
            end += 1
        cards.append(card)
        index = end if heading or labelled_title else index + 1
    return cards


def _table_cards(source):
    lines = source["content"].splitlines()
    cards = []
    for index in range(len(lines) - 1):
        header, delimiter = lines[index].strip(), lines[index + 1].strip()
        if not (header.startswith("|") and header.endswith("|")
                and re.fullmatch(r"\|(?:\s*:?-{3,}:?\s*\|)+", delimiter)):
            continue
        columns = [c.strip() for c in header[1:-1].split("|")]
        keys = [attribute_of(c) for c in columns]
        name_column = next((i for i, k in enumerate(keys) if k == "full"), None)
        if name_column is None and columns and roles_in(columns[0]) and not keys[0]:
            name_column = 0  # «| Direttore tecnico | C.F. |»: la colonna del ruolo nomina
        if name_column is None:
            continue
        preceding = index - 1
        while preceding >= 0 and not lines[preceding].strip():
            preceding -= 1
        title = lines[preceding].strip() if preceding >= 0 else ""
        end = index + 2
        while end < len(lines) and lines[end].strip().startswith("|"):
            row = lines[end].strip()
            cells = [c.strip() for c in row.strip("|").split("|")]
            end += 1
            if len(cells) != len(columns) or not (name := person_name(cells[name_column])):
                continue
            card = _new_card(name, source, row)
            card["table"] = {"title": title, "header": header, "delimiter": delimiter, "row": row}
            for column, key, cell in zip(columns, keys, cells):
                if key == "role":
                    if role := _role_record(cell, row, source.get("chunk_id"), title):
                        card["roles"].append(role)
                elif key in {"full", None}:
                    continue
                elif value := clean_value(key, cell):
                    _put(card, key, value, row)
            for role_source in ([columns[name_column]] if name_column == 0 and roles_in(
                    columns[0]) else []) + ([title] if roles_in(title) else []):
                if role := _role_record(role_source, title or header, source.get("chunk_id"),
                                        title):
                    role["quote"] = title if role_source == title else header
                    card["roles"].append(role)
            cards.append(card)
    return cards


def _line_cards(source):
    """«- Nome Cognome: ruolo …» o prosa con il nome e i suoi attributi/ruoli."""
    cards = []
    for line in source["content"].splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("|", "#")):
            continue
        named = re.fullmatch(r"(?:[-*•]\s+)?(?:\*\*|__)?([^:*_\n]{4,60}?)(?:\*\*|__)?\s*"
                             r"(?::|\s[-–—]\s)\s*(.+)", stripped)
        holder = re.fullmatch(r"(?:\*\*|__)?(" + PERSON_NAME.pattern + r")(?:\*\*|__)?"
                              r"(?:\s*[,;(]\s*(.*))?\.?", re.sub(r"\*\*|__", "", named[2]).strip()
                              ) if named and canonical_roles(named[1]) else None
        if holder and (name := person_name(holder[1])):
            # «- Legale rappresentante: Nome Cognome (dal …)»: il ruolo è l'etichetta.
            card = _new_card(name, source, stripped)
            if role := _role_record(named[1] + " " + (holder[2] or ""), stripped,
                                    source.get("chunk_id")):
                card["roles"].append(role)
                cards.append(card)
            continue
        if named and (name := person_name(named[1])):
            card = _new_card(name, source, stripped)
            body = re.sub(r"\*\*|__", "", named[2])
            if role := _role_record(_first_clause(body), stripped, source.get("chunk_id")):
                card["roles"].append(role)
            for key, value in _prose_attributes(body).items():
                _put(card, key, value, stripped)
            if card["roles"] or card["attributes"]:
                cards.append(card)
            continue
        for sentence in re.split(r"(?<=[.;])\s+(?=[A-ZÀ-Ý])", re.sub(r"\*\*|__", "", stripped)):
            match = re.match(r"\s*(?:(?:il|la|lo)\s+)?(" + PERSON_NAME.pattern + r")\s*,?\s+(.+)",
                             sentence)
            if not match or not (name := person_name(match[1])):
                continue
            rest = match[2]
            card = _new_card(name, source, stripped)
            for key, value in _prose_attributes(rest).items():
                _put(card, key, value, stripped)
            affirmed = re.search(r"(?:^|[,;]\s*|\s)((?:è|e'|ricopre|riveste|svolge|esercita|"
                                 r"assume|ha assunto|risulta|opera come|funge da|"
                                 r"in qualità di)\b.*)$", rest, re.I | re.S)
            if affirmed and (role := _role_record(_first_clause(affirmed[1]), stripped,
                                                  source.get("chunk_id"))):
                card["roles"].append(role)
            if card["roles"] or card["attributes"]:
                cards.append(card)
    return cards


def _first_clause(value):
    """Il ruolo fino alla prima frase o al primo «;», senza le precisazioni seguenti."""
    return re.split(r"(?<=[\w)])\.\s+(?=[A-ZÀ-Ý*])|;", value, maxsplit=1)[0]


def sentences(value):
    return [part for part in re.split(r"(?<=[\w).])[.;]\s+(?=[A-ZÀ-Ý*])|\n",
                                      re.sub(r"\*\*|__", "", value)) if part.strip()]


def _scope(role, sentence, *, same_line):
    """Lo stato del ruolo secondo una frase della stessa persona che nomina quel ruolo (o, nella
    riga che lo afferma, «la carica»): cessazione o negazione lo chiudono, un dubbio lo rende
    incerto."""
    low = _NON_EQUIVALENCE.sub(" ", text(sentence))
    if not (set(role["roles"]) & canonical_roles(sentence)
            or same_line and _ROLE_TOPIC.search(low)):
        return
    if _CEASED.search(low) or _DENIAL.search(low):
        role["status"] = "ceased"
        end = re.search(_DATE, low)
        if end and parse_date(end[0]) and not role["end"]:
            role["end"] = parse_date(end[0]).isoformat()
    elif _UNCERTAIN.search(low) and role["status"] == "active":
        role["status"] = "uncertain"


_CACHE = {}


def cards(source):
    if source.get("category") == "general":
        return []
    key = (source.get("chunk_id"), source.get("file_id"), source.get("content"))
    if key not in _CACHE:
        if len(_CACHE) > 4096:
            _CACHE.clear()
        _CACHE[key] = _cards(source)
    return deepcopy(_CACHE[key])


def _cards(source):
    found = _section_cards(source) + _table_cards(source) + _line_cards(source)
    for card in found:
        first, last = card["attributes"].get("first"), card["attributes"].get("last")
        if first and last and name_key(first["value"] + " " + last["value"]) != card["key"]:
            card["conflicts"].add("name")
    return found


def keys_of(card):
    values = card["attributes"]
    return {k: text(values[k]["value"]) for k in ("cf", "order", "number") if k in values}


def _shared_key(first, second):
    a, b = keys_of(first), keys_of(second)
    return bool((a.get("cf") and a.get("cf") == b.get("cf")) or (
        a.get("order") and a.get("number") and a.get("order") == b.get("order")
        and a.get("number") == b.get("number")))


def people(sources, name):
    """Le schede unite della persona name: una per gruppo di identità.

    Torna [] se la persona è ambigua (due CF per lo stesso nome, un CF per due nomi).
    """
    every = [card for source in sources for card in cards(source)]
    wanted = name_key(name)
    own = [c for c in every if c["key"] == wanted]
    if not own:
        return []
    cfs = {keys_of(c).get("cf") for c in own} - {None}
    if len(cfs) > 1:
        return []
    if any(keys_of(c).get("cf") in cfs and c["key"] != wanted for c in every):
        return []
    groups = []
    for card in own:
        joined = [g for g in groups if any(
            (card["file_id"] is not None and card["file_id"] == other["file_id"])
            or _shared_key(card, other) for other in g)]
        merged = [card]
        for group in joined:
            groups.remove(group)
            merged.extend(group)
        groups.append(merged)
    return [_merge(group) for group in groups]


def _merge(group):
    attributes, conflicts, roles, lines = {}, set(), [], []
    for card in group:
        conflicts |= card["conflicts"]
        lines.extend(card["lines"])
        for key, item in card["attributes"].items():
            old = attributes.get(key)
            if old and not same_value(key, old["value"], item["value"]):
                conflicts.add(key)
            elif not old:
                attributes[key] = {**item, "chunk_id": card["chunk_id"], "card": card}
        for role in card["roles"]:
            if role not in roles:
                roles.append(role)
    for key in conflicts:
        attributes.pop(key, None)
    # Una frase della persona che nega, chiude o rende incerto quel ruolo vale per il ruolo;
    # una negazione su altro (un'equivalenza, un indirizzo, la documentazione) non lo tocca.
    for role in roles:
        own = text(role["text"])
        for line in dict.fromkeys([role["quote"], *lines]):
            for sentence in sentences(line):
                if own not in text(sentence):  # la frase che afferma il ruolo è già valutata
                    _scope(role, sentence, same_line=line == role["quote"])
    return {"name": group[0]["name"], "key": group[0]["key"], "attributes": attributes,
            "roles": roles, "cards": group, "conflicts": conflicts, "lines": lines}


# Dati che identificano la persona: se due schede dello stesso nome li contraddicono, sono
# forse due persone; nessun dato passa. Un recapito diverso toglie solo quel dato.
IDENTIFYING = {"cf", "date", "birth", "first", "last", "name"}


def person(sources, name):
    """La sola scheda unita di name con attributi personali, o None se assente o ambigua."""
    found = [p for p in people(list(sources), name) if p["attributes"] or p["roles"]]
    if any(p["conflicts"] & IDENTIFYING for p in found):
        return None
    with_identity = [p for p in found if set(p["attributes"]) - {"first", "last", "full", "role"}]
    if len(with_identity) == 1:
        return with_identity[0]
    return found[0] if len(found) == 1 else None


def valid_roles(found, reference):
    return [r for r in found["roles"] if role_valid(r, reference)]


def holders(sources, role_label, reference):
    """Le persone che alla data hanno il ruolo di dominio di role_label: [(persona, ruolo)]."""
    # The asked role is specific («amministratore delegato» is not any «amministratore»);
    # a held role implies its generic form («amministratore unico» is an «amministratore»).
    wanted = {key for key, *_ in roles_in(role_label)}
    if not wanted:
        return []
    sources = list(sources)
    names = {}
    for source in sources:
        for card in cards(source):
            if any(set(r["roles"]) & wanted for r in card["roles"]):
                names.setdefault(card["key"], card["name"])
    result = []
    for name in names.values():
        found = person(sources, name)
        if not found:
            continue
        if any(set(r["roles"]) & wanted and r["status"] != "active" for r in found["roles"]) and (
                not any(set(r["roles"]) & wanted and role_valid(r, reference)
                        for r in found["roles"])):
            continue
        roles = [r for r in valid_roles(found, reference) if set(r["roles"]) & wanted]
        if roles:
            result.append((found, roles[0]))
    return result


def role_value(role, wanted=()):
    """La forma letterale del ruolo da scrivere: quella richiesta, altrimenti tutto il ruolo
    senza precisazioni di società, scenario o date."""
    spans = roles_in(role["text"])
    for key, literal, *_ in spans:
        if key in set(wanted) or _IMPLIED.get(key) in set(wanted):
            return literal
    head = re.split(r"\s+(?:della|dello|del|di|presso|in|nella|nello|nel|per|dal|dall'|"
                    r"a decorrere|con decorrenza|fino|sino)\b|[,;(]", role["text"].strip(),
                    maxsplit=1)[0].strip(" .:")
    return head if canonical_roles(head) else spans[0][1] if spans else None


_REFERENCE = re.compile(
    r"\b(?:riferit[ioae]\s+al(?:la\s+data\s+del)?|alla\s+data\s+(?:del|di)|aggiornat[ioae]\s+al|"
    r"data\s+di\s+riferimento\s*(?::|è|e')?|valid[ioae]\s+al)\s*(" + _DATE + r")")


def reference_date(data, today=None):
    """La data a cui valgono i ruoli: quella dichiarata dall'utente nella richiesta, se c'è,
    altrimenti oggi."""
    quotes = [item.get("user_quote", "") for item in data.get("user_context") or []
              if item.get("provenance") == "USER"]
    found = {parse_date(m[1]) for q in quotes for m in _REFERENCE.finditer(text(q))} - {None}
    if len(found) == 1:
        return next(iter(found))
    return today or datetime.now(UTC).date()
