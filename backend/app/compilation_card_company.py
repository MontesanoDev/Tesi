"""v7: the data of the company in the clause of whoever signs (ADR-29).

Many FORMs ask, after the name of the signer, a seat and the contacts. For a person who signs for
a company they are the company's: the subject check refuses them there, and rightly, because
nothing in the FORM says whose they are. The USER can say it. When the signer acts for the company
the card proposes those values in one box, each with its source; nothing is written before the
yes. The value stays SOURCE, the confirmation is USER, a corrected value is USER.

Never proposed: birth, residence, tax code, professional register, social security positions.
Nobody acting in their own name, no company or more than one: no proposal, the slots are typed by
hand. Sources, analysis and subject check are untouched: this is read again at every derivation
and holds only while the same signer, company and values stand.
"""

import re
from copy import deepcopy

from app.compilation_card_signer import WITH
from app.compilation_card_text import MARKER

KEY = "societa:"
STORE = "dati_societa"  # In the audit: what may be proposed, for each signatory block.

# ------------------------------------------------------------------------- what the FORM asks

_PERSONAL_PLACE = re.compile(r"\bnat[oaie]\b|\bnascit|\bresident|\bresidenz|\bdomicili", re.I)
_PERSONAL = re.compile(
    r"\bcodice\s+fiscale\b|\bc\.\s?f\b|\bcf\b|\balbo\b|\bordine\b|\bcollegi|\biscri|\bmatricol|"
    r"\bposizion|\bqualit|\btitolo\b|\bcittadin|\bdocument|\bidentit|\bruolo\b|\bcarica\b|"
    r"\bpersonal", re.I)
_SEAT = re.compile(r"\b(?:studio|sede|uffici[oe])\b", re.I)
_OPERATING = re.compile(r"\boperativ", re.I)
_CONTACTS = {
    "pec": re.compile(r"\bpec\b|posta\s+(?:elettronica\s+)?certificata", re.I),
    "email": re.compile(r"\be-?\s?mail\b|\bmail\b|posta\s+elettronica(?!\s+certificata)", re.I),
    "phone": re.compile(r"\btelefon|\btel\b", re.I),
    "mobile": re.compile(r"\bcellular|\bcell\b|\bmobile\b", re.I),
    "fax": re.compile(r"\bfax\b", re.I),
    "vat": re.compile(r"\bpartita\s+iva\b|\bp\.?\s?iva\b", re.I)}
_STREET = re.compile(r"\b(?:via|viale|corso|piazza|indirizzo)\b[^\w]*(?:\w+[^\w]*)?$", re.I)
_HOUSE = re.compile(r"\b(?:numero|civico|num|nr?)\b[^\w]*$", re.I)
_CAP = re.compile(r"\bcap\b|\bc\.a\.p\b|codice\s+(?:di\s+avviamento\s+)?postale", re.I)
_PROVINCE = re.compile(r"\bprov(?:incia)?\b[^\w]*$", re.I)
_CITY = re.compile(r"\b(?:comune|citt[aà])\b", re.I)
_PLACE = {"street", "house", "cap", "city", "province", "seat"}
LABELS = {"street": "Via", "house": "Numero civico", "cap": "CAP", "city": "Comune",
          "province": "Provincia", "seat": "Sede", "vat": "Partita IVA",
          "email": "Indirizzo e-mail", "pec": "Indirizzo PEC", "phone": "Telefono",
          "mobile": "Cellulare", "fax": "Fax"}


def _asked(before, scope, previous):
    """(datum, scope) of one slot, from the words printed since the slot before it."""
    if _PERSONAL_PLACE.search(before):
        return None, "person"
    if _PERSONAL.search(before):
        return None, scope
    if _SEAT.search(before):
        scope = "operating" if _OPERATING.search(before) else "company"
    contacts = [prop for prop, words in _CONTACTS.items() if words.search(before)]
    if contacts:
        # After the residence of a person, the contacts are that person's.
        return (contacts[0] if len(contacts) == 1 and scope != "person" else None), scope
    if scope not in {"company", "operating"}:
        return None, scope
    if _CAP.search(before):
        return "cap", scope
    if _STREET.search(before):
        return "street", scope
    if _HOUSE.search(before) and previous == "street":
        return "house", scope
    if _PROVINCE.search(before) or before.strip() == "(" and previous == "city":
        return "province", scope
    if _SEAT.search(before) or _CITY.search(before):
        return "city", scope
    return None, scope


def slots(data, group):
    """{slot: (datum, seat, words before it)} of the company in the block of this signer."""
    from app.compilation_card_signer import block

    free = [c for c in block(data, group) if c not in group["targets"]]
    candidates = data["catalog"]["candidates"]
    places = {candidates[c]["context_id"] for c in [*free, *group["targets"], group["name_id"]]
              if c in candidates}
    found, scope, previous = {}, None, None
    for paragraph in (p for b in data["catalog"]["blocks"] for p in b["paragraphs"]):
        if paragraph["id"] not in places:
            continue
        marked, end = paragraph.get("text_with_fields") or "", 0
        for match in MARKER.finditer(marked):
            before, end = marked[end:match.start()], match.end()
            asked, scope = _asked(re.sub(r"[_…]+|\.{3,}", " ", before), scope, previous)
            previous = asked
            if asked and match[1] in free:
                found[match[1]] = (asked, scope if asked in _PLACE else "company", before)
    asked = {prop for prop, _, _ in found.values()}
    if "street" not in asked:  # «con sede in ____» and nothing else about it: all of it.
        found = {c: ("seat" if prop == "city" and not asked & {"cap", "house", "province"}
                     else prop, seat, before) for c, (prop, seat, before) in found.items()}
    return found


# ------------------------------------------------------------------------- what the sources say

_TYPED = re.compile(r"(?P<mail>[\w.+'-]+@[\w-]+(?:\.[\w-]+)+)|"
                    r"(?P<number>(?:\bIT\s?)?\+?\d[\d\s./()-]{4,}\d)")
_OTHERS = re.compile(r"\bnon\b|\bnessun|\bprecedent|\bcessat|\bdismess|\bpersonal|\bprivat|"
                     r"\breferent|\bresponsabil|\bdirettor|\bamministrator|\bsoci[oa]\b|\bex\b",
                     re.I)
_ROAD = r"(?:via|viale|corso|piazza|piazzale|piazzetta|largo|vicolo|strada|contrada|lungomare)"
_CITY_NAME = r"[A-ZÀ-Ý][^\W\d_]+(?:[ '’-][^\W\d_]+){0,4}"
_NUMBER = r"\d+(?:\s?/?[A-Za-z])?(?:/[A-Za-z0-9]+)?"
_ADDRESS = re.compile(
    rf"(?P<address>(?P<street>(?i:{_ROAD})\s+[^,;()]*?[^\W\d_][^,;()]*?)"
    rf"(?:,?\s+(?:(?i:n\.?|civico)\s*)?(?P<house>{_NUMBER}))?)"
    r"(?:(?:\s*[,–-]\s*|\s+(?=\d{5}\b))(?:(?P<cap>\d{5})\s+)?"
    rf"(?P<city>{_CITY_NAME})\s*(?:\((?P<province>[A-Z]{{2}})\))?(?:,?\s*(?i:italia))?)?")
_TOWN = re.compile(rf"(?P<city>{_CITY_NAME})\s*\((?P<province>[A-Z]{{2}})\)")
_PART = (("house", re.compile(r"\bcivico\b", re.I)), ("cap", _CAP),
         ("province", re.compile(r"\bprovincia\b", re.I)), ("city", _CITY),
         ("street", re.compile(r"\b(?:via|indirizzo)\b", re.I)))
_SHAPE = {"house": _NUMBER, "cap": r"\d{5}", "province": rf"[A-Z]{{2}}|{_CITY_NAME}",
          "city": _CITY_NAME}


def _typed(line):
    """[(datum, value)] of the contacts and of the VAT number written on this line."""
    found, start = [], 0
    for match in _TYPED.finditer(line):
        label, start = line[start:match.start()], match.end()
        named = [prop for prop, words in _CONTACTS.items() if words.search(label)]
        value = " ".join(match[0].split()).strip(" .")
        if len(named) != 1:
            continue
        digits = re.sub(r"\D", "", value)
        if (named[0] in {"pec", "email"}) != bool(match["mail"]) or named[0] == "vat" and (
                len(digits) != 11):
            continue
        found.append((named[0], value))
    return found


def _seats(line):
    """[(seat, datum, value)] of the address written on this line for a seat."""
    plain = re.sub(r"\*\*|__", "", line).strip(" -•|\t")
    if not (match := re.match(rf"(?P<label>[^:|]*?\bsede\b[^:|]*?)\s*(?:[:|]\s*|\s(?={_ROAD}\s))"
                              r"(?P<value>.+)$", plain, re.I)):
        return []
    label, value = match["label"], match["value"].strip(" .;|")
    if re.search(r"\bsecondari|\bunit[aà]\s+local", label, re.I):
        return []
    kinds = [kind for kind, words in (("company", r"\blegal"), ("operating", r"\boperativ"))
             if re.search(words, label, re.I)] or ["company"]
    part = next((prop for prop, words in _PART if words.search(label)), None)
    if part in _SHAPE:
        parts = {part: value} if re.fullmatch(_SHAPE[part], value) else {}
    elif whole := _ADDRESS.fullmatch(value) or _TOWN.fullmatch(value):
        parts = {k: v.strip() for k, v in whole.groupdict().items() if v}
        if re.search(r"\d", parts.get("street", "")) and "house" not in parts:
            return []  # Where the number ends is not certain.
        if "house" not in parts:
            parts.pop("address", None)  # Said elsewhere, or nowhere: never a whole address.
        if "city" in parts:
            parts["seat"] = value
    else:
        parts = {}
    return [(kind, prop, found) for kind in kinds for prop, found in parts.items()]


def _same(prop, value):
    from app.compilation_role_records import _text

    digits = re.sub(r"\D", "", value)
    if prop in {"vat", "phone", "mobile", "fax"}:
        return digits if prop == "vat" else re.sub(r"^(?:00)?39(?=\d{8})", "", digits)
    return re.sub(r"[\s,.]+", " ", _text(value)).strip()


def _of_company(source, line, fact, source_map, company, people):
    """The line speaks of this company: it, or its heading, names it. In the documents of the
    company itself it is enough that nobody else is named in the document."""
    from app.compilation_person_cards import cards
    from app.compilation_subject_check import COMPANY, evidence_owner, named_in, same_company

    known = {"company": [company], "person": people}
    if _OTHERS.search(line) or named_in(line, known)["person"] or any(
            line.strip() in {x.strip() for x in card["lines"]} for card in cards(source)):
        return False
    owner = evidence_owner(fact, source_map, known)
    if owner["result"] != "unverifiable":
        return owner["result"] == "verified"
    own = [s["content"] for s in source_map.values() if s["file_id"] == source["file_id"]]
    named = [m[0] for text in own for m in COMPANY.finditer(text)]
    return source.get("category") == "company" and bool(named) and all(
        same_company(name, company) for name in named)


def facts(source_map, company, people):
    """{(seat, datum): validated fact}: what the sources say of the company, line by line.

    Two different values for one datum are no proposal; for a part of the address, none of it."""
    from app.compilation_global import _shared_facts

    found, clashing = {}, set()
    for chunk in sorted(source_map, key=lambda c: (source_map[c]["file_id"],
                                                   source_map[c]["chunk_index"]), reverse=True):
        source = source_map[chunk]
        if source.get("category") == "general":
            continue
        for line in source["content"].splitlines():
            read = [*(("company", prop, value) for prop, value in _typed(line)), *_seats(line)]
            for seat, prop, value in read:
                if prop == "province" and len(value) != 2:
                    continue  # «Bari» and «BA» are the same province: its abbreviation is used.
                fact = _shared_facts({"f": {
                    "subject": company, "entity": "company", "aspect": "identity",
                    "property": prop, "value": value, "evidence": [
                        {"chunk_id": chunk, "quote": line.strip()}]}}, source_map,
                    reject_empty=True)["f"]
                if fact["validation"] != "GROUNDED_PROPOSAL" or not _of_company(
                        source, line, fact, source_map, company, people):
                    continue
                known = found.setdefault((seat, prop), fact)
                if _same(prop, known["value"]) != _same(prop, value):
                    clashing.add((seat, prop))
    for seat, prop in list(clashing):
        if prop in _PLACE | {"address"}:
            clashing |= {(seat, p) for p in _PLACE | {"address"}}
    return {k: f for k, f in found.items() if k not in clashing}


def _value(asked, seat, before, known, props):
    """(value, fact) for one slot. A preprinted «via» takes the place of that very word only:
    another kind of street is not altered, it is typed by hand."""
    # Without a slot for the number, the street is written with it.
    prop = "address" if asked == "street" and "house" not in props else asked
    fact = known.get((seat, prop))
    if fact is None:
        return None
    value = fact["value"]
    if asked == "street" and re.search(r"\bvia(?:/piazza)?\s*$", before, re.I):
        street = re.fullmatch(r"via\s+(.+)", value, re.I)
        if not street:
            return None
        value = street[1]
    return value, fact


# ------------------------------------------------------------------------- for whom they sign

_OWN = re.compile(r"^\W*(?:in\s+)?proprio\b|\bin\s+proprio\b|\bliber[oi]\s+professionist|"
                  r"\bprofessionista\s+(?:singol|individual)|\bpersona\s+fisica\b|"
                  r"\b(?:ditta|impresa)\s+individuale\b|\blavorator\w+\s+autonom", re.I)
_COMPANY = re.compile(r"\bsociet[aà]\b|\bimpres[ae]\b|\bcooperativ|\bconsorzi|"
                      r"\boperatore\s+economico\b|\blegale\s+rappresentante\b|\bprocurator", re.I)
_ASPECTS = {"participation", "legal_type", "representation"}


def _forms(labels):
    """These options say for whom one signs."""
    return any(_OWN.search(x) or _COMPANY.search(x) for x in labels)


def asks_form(data, q):
    """This open question decides for whom one signs."""
    from app import compilation_card_voices as voices

    if q.get(voices.BOX):
        return _forms(voices.name(data, c) for c in voices.same_list(data, q[voices.BOX]))
    if q["kind"] == "choice":
        return _forms([q["label"], *q["alternatives"]])
    item = data["audit"].get("conditions", {}).get(q.get("condition_id"), {})
    return q["kind"] == "applicability" and item.get("aspect") in _ASPECTS and _forms(
        [q.get("condition") or ""])


def _participation(data):
    """[(what the USER said yes or no to, yes?)] about the form of participation."""
    from app import compilation_card_options as options_of
    from app import compilation_card_voices as voices

    said, fields = [], {f["candidate_id"]: f for f in data["audit"].get("fields", [])}
    for gid, group in options_of.alternatives(data).items():
        labels = {cid: o["label"] for cid, o in group["options"].items()}
        chosen = options_of.chosen_option(data, gid)
        if chosen and _forms([group.get("label") or "", *labels.values()]):
            inside = options_of.regions(data, group).get(chosen, [])
            said.append((" ".join([labels[chosen], *(
                str(f.get("proposed_value") or "") for c, f in fields.items()
                if data["catalog"]["candidates"].get(c, {}).get("context_id") in inside)]), True))
    conditions = data["audit"].get("conditions", {})
    for key, receipt in (data.get("dialogue") or {}).get("answers", {}).items():
        if receipt.get("provenance") != "USER" or receipt.get("applies") not in {True, False}:
            continue
        if box := receipt.get(voices.BOX):
            if _forms([voices.name(data, c) for c in voices.same_list(data, box)]):
                said.append((f"{voices.name(data, box)} {receipt.get('question') or ''}",
                             receipt["applies"]))
        elif key.startswith("condition:") and not any(receipt.get(x) for x in (
                "condition_group", WITH)):
            item = conditions.get(key.removeprefix("condition:"), {})
            quote = (item.get("form_evidence") or {}).get("quote") or ""
            if item.get("aspect") in _ASPECTS and _forms([quote]):
                said.append((quote, receipt["applies"]))
    return said


def acts_for(data, company, name, corpus):
    """Whether this signer acts for the company: by the form of participation the USER chose;
    without one, by a power of representation the sources record at the reference date."""
    from app.compilation_person_cards import (
        REPRESENTATION,
        person,
        reference_date,
        valid_roles,
    )
    from app.compilation_subject_check import COMPANY, named_in, same_company

    said = _participation(data)
    yes = [text for text, applies in said if applies]
    if any(_OWN.search(text) for text in yes):
        return False
    if any(_COMPANY.search(text) or named_in(text, {"company": [company], "person": []})[
            "company"] for text in yes):
        return True
    if yes or any(_COMPANY.search(text) for text, applies in said if not applies):
        return False  # Another form of participation, or not for a company.
    found = person(corpus, name)
    return any(set(role["roles"]) & REPRESENTATION and all(
        same_company(m[0], company) for m in COMPANY.finditer(role["quote"]))
        for role in (valid_roles(found, reference_date(data)) if found else []))


def _company(audit):
    """The one company of the sources, as the analysis names it; None if there are several."""
    from app.compilation_subject_check import known_subjects, same_company

    names = sorted(known_subjects(audit)["company"], key=len, reverse=True)
    return names[0] if names and all(same_company(names[0], n) for n in names) else None


# ------------------------------------------------------------------------- proposal and yes

def _blocked(data):
    """Slots where the export refuses any SOURCE value: proposing one would be a false promise."""
    from app.compilation_form_applicability import blocked_fields as inapplicable
    from app.compilation_form_option_scope import blocked_fields as option_blocked
    from app.compilation_segments import unassessed_fields, uncertain_fields
    from app.compilation_table_scope import blocked_fields as table_blocked

    return (inapplicable(data) | option_blocked(data) | table_blocked(data)
            | unassessed_fields(data) | uncertain_fields(data)
            | set(data["audit"].get("value_completeness") or {}))


def _proposals(data, layout, project_id, sources):
    """{signer's name slot: company, signer, values}: read again at every derivation."""
    from app.compilation_card_signer import _groups
    from app.compilation_global import _allowed_sources
    from app.compilation_person_cards import cards
    from app.compilation_sessions import validate_value
    from app.compilation_source_reuse import _selection

    groups = {n: g for n, g in _groups(data).items() if slots(data, g)}
    company = _company(data["audit"]) if groups else None
    if not company:
        return {}
    source_map = _allowed_sources(project_id, sources)
    corpus = list(source_map.values())
    known = facts(source_map, company, sorted({c["name"] for s in corpus for c in cards(s)}))
    users, blocked, result = (data.get("dialogue") or {}).get("user_values", {}), _blocked(data), {}
    for name_id, group in groups.items():
        asked = slots(data, group)
        props, values = {prop for prop, _, _ in asked.values()}, {}
        for cid, (prop, seat, before) in asked.items():
            found = _value(prop, seat, before, known, props)
            if not found or cid in blocked or cid in users:
                continue
            value, fact = found
            proof = fact["source_evidence"][0]
            checked = validate_value(layout, {"id": cid, "label": LABELS[prop],
                                              "entity": "company"}, value,
                                     source_map[proof["chunk_id"]], proof["quote"])
            if not checked["validation_codes"] and checked["written_value"] == value:
                values[cid] = {"dato": prop, "valore": value, "fatto": fact}
        if values:
            name = (_selection(data, name_id) or (None,))[0]
            result[name_id] = {"societa": company, "firmatario": name, "valori": values,
                               "agisce": bool(name) and acts_for(data, company, name, corpus)}
    return result


def _stands(proposal, receipt):
    return bool(proposal and proposal["agisce"]
                and all(receipt.get(k) == proposal[k] for k in ("societa", "firmatario")))


def complete(data, audit, layout, project_id, sources):
    """The audit with what may be proposed and, after the yes, with the confirmed values."""
    proposals = _proposals({**data, "audit": audit}, layout, project_id, sources)
    if not proposals:
        return audit
    dialogue, confirmed = data.get("dialogue") or {}, {}
    answers = dialogue.get("answers", {})
    for name_id, proposal in proposals.items():
        receipt = answers.get(KEY + name_id, {})
        if (receipt.get("provenance") != "USER" or receipt.get("applies") is not True
                or not _stands(proposal, receipt)):
            continue
        for cid, item in proposal["valori"].items():
            if receipt.get("proposta", {}).get(cid) == _shown(item) and "field:" + cid not in \
                    answers:
                confirmed[cid] = (KEY + name_id, proposal, item)
    return {**audit, STORE: proposals, "fields": [
        _confirmed(data, field, *confirmed[field["candidate_id"]])
        if field["candidate_id"] in confirmed else field for field in audit["fields"]]}


def _shown(item):
    """What the USER saw and confirmed: the value and the line it comes from."""
    proof = item["fatto"]["source_evidence"][0]
    return {"valore": item["valore"], "chunk_id": proof["chunk_id"], "quote": proof["quote"]}


def _confirmed(data, field, key, proposal, item):
    from app.compilation_source_reuse import _PROPOSAL_KEYS

    cid = field["candidate_id"]
    place = data["catalog"]["candidates"][cid]["context_id"]
    text = next(p["text"] for b in data["catalog"]["blocks"] for p in b["paragraphs"]
                if p["id"] == place)
    return {**{k: v for k, v in field.items() if k not in _PROPOSAL_KEYS},
            "label": field.get("label") or LABELS[item["dato"]], "kind": "data",
            "entity": "company", "property": item["dato"], "disposition": "value",
            "conditions": [], "condition_checks": {}, "validation": "REVIEW_REQUIRED",
            "validation_errors": [], "proposal_grounding": "GROUNDED_PROPOSAL",
            "proposed_value": item["valore"], "value": None, "written_value": None,
            "source_evidence": deepcopy(item["fatto"]["source_evidence"]),
            "form_evidence": field.get("form_evidence") or {"paragraph_id": place, "quote": text},
            "coverage": {"state": "PROPOSED", "origin": "BACKEND",
                         "reason": "Dato della società confermato dall'utente"},
            # The subject is the USER's word: the refusal of the ordinary check stays recorded.
            "company_data": {"method": "company_data_confirmed", "receipt": key,
                             "company": proposal["societa"], "signer": proposal["firmatario"],
                             "fact": deepcopy(item["fatto"]),
                             "original_validation_errors": list(
                                 field.get("validation_errors") or []),
                             "original_conditions": list(field.get("conditions") or [])},
            "semantic_review_required": True}


def expire(data):
    """An answer given for another signer, or for a company they no longer act for, is void."""
    from app.compilation_cards import withdraw

    proposals = data["audit"].get(STORE) or {}
    for key, receipt in list(data["dialogue"].get("answers", {}).items()):
        proposal = proposals.get(key.removeprefix(KEY))
        if key.startswith(KEY) and proposal and not _stands(proposal, receipt) and (
                receipt.get("applies") is True
                or receipt.get("firmatario") != proposal["firmatario"]):
            withdraw(data, key)


# ------------------------------------------------------------------------- the card

def questions(data, asked):
    """The box of the company data, once the signer and the form of participation are known."""
    answers = (data.get("dialogue") or {}).get("answers", {})
    found = [{"key": KEY + name_id, "kind": "applicability", "label": "Dati della società",
              "condition": "Dati della società nella clausola di chi firma", "context": "",
              "alternatives": [], "field_ids": list(p["valori"]), "impact": len(p["valori"]),
              "unlocks": len(p["valori"]), "societa": p["societa"],
              "firmatario": p["firmatario"], "valori": p["valori"]}
             for name_id, p in (data["audit"].get(STORE) or {}).items()
             if p["agisce"] and KEY + name_id not in answers]
    # First the USER says for whom they sign.
    return [] if found and any(asks_form(data, q) for q in asked) else found


def proposed(data, name_id):
    return ((data["audit"].get(STORE) or {}).get(name_id) or {}).get("valori", {})


def fields(q):
    """The values of the box as public data, each with its source."""
    from app.compilation_cards import _source

    return [{"id": cid, "etichetta": LABELS[item["dato"]], "valore": item["valore"],
             "fonte": _source(item["fatto"]["source_evidence"]), "alternative": []}
            for cid, item in q["valori"].items()]


def read(q, answer):
    """[(slot, value or None)] that the USER changed; an untouched value keeps its source."""
    if answer.id_opzione != "si":
        if answer.campi:
            raise ValueError("Per scrivere questi dati scegli Sì")
        return []
    changed = []
    for cid, typed in (answer.campi or {}).items():
        if cid not in q["valori"]:
            raise ValueError("Campo non previsto da questa domanda")
        if (value := typed.strip()) != q["valori"][cid]["valore"]:
            changed.append((cid, value or None))
    return changed


def receipt(q):
    """What the answer is bound to."""
    return {"societa": q["societa"], "firmatario": q["firmatario"],
            "proposta": {cid: _shown(item) for cid, item in q["valori"].items()}}
