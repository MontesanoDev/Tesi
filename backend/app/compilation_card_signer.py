"""v7: who signs, and the data of the signer in one box (ADR-29).

The persons come from the sources, each with a role valid at the reference date and its line; none
is suggested. What the box shows for a person is what the ordinary derivation writes once that
person is chosen: this module asks it in advance and stores nothing. The slots of the same line
that no source answers are listed too, to be typed by hand: a value the verification refused is
never offered, only the fact that it was refused.
"""

import re

from app.compilation_card_text import printed

PERSON, OTHER = "persona_", "altra_persona"
WITH = "insieme_a"  # The receipt of a datum typed in the box names the question of its person.
_LABELS = {"birth": "Luogo di nascita", "birth_province": "Provincia di nascita",
           "date": "Data di nascita", "cf": "Codice fiscale", "residence": "Comune di residenza",
           "residence_province": "Provincia di residenza", "address": "Via di residenza",
           "house": "Numero civico", "role": "Ruolo"}
_NO_VALUE = {"signature", "decorative", "choice", "declaration"}


def _groups(data):
    from app.compilation_conversation import signer_names
    from app.compilation_source_reuse import _signatory_groups

    names = signer_names(data)
    return {g["name_id"]: g for g in _signatory_groups(data) if g["name_id"] in names}


def names(data):
    """The slots where whoever signs writes the name."""
    return set(_groups(data))


def group_of(data, q):
    """The signatory block this question names, None for any other question."""
    return _groups(data).get(q["field_ids"][0]) if q["kind"] == "value" and len(
        q["field_ids"]) == 1 else None


def _documented(field):
    from app.compilation_global_dialogue import documented_proposal

    return documented_proposal(field)


def block(data, group):
    """The slots of the signer after the name: the ones the FORM labels as personal, and the ones
    printed in the same lines that nothing else fills or asks."""
    from app.compilation_cards import form_fact
    from app.compilation_conversation import _form_position, person_groups

    candidates = data["catalog"]["candidates"]
    known = {f["candidate_id"]: f for f in data["audit"].get("fields", [])}
    name_id, targets = group["name_id"], group["targets"]
    places = {candidates[c]["context_id"] for c in targets if c in candidates}
    others = {c for n, members in person_groups(data).items() if n != name_id for c in members}
    position = form_fact(data, "position", _form_position)

    def key(cid):
        return position.get(cid, 10**6), (candidates[cid].get("range") or [0])[0]

    answers = (data.get("dialogue") or {}).get("answers", {})

    def free(cid):
        field = known.get(cid, {})
        conditions = field.get("conditions") or []
        # The conditions of a refused proposal went with it; only an excluded part stays closed.
        held = any(answers.get("condition:" + c, {}).get("applies") is False
                   for c in conditions) or conditions and not field.get("validation_errors")
        return not (_documented(field) or field.get("alternatives") or held
                    or field.get("kind") in _NO_VALUE or cid in others)

    return sorted((c for c, item in candidates.items()
                   if item["type"] == "text" and c in data["writable_ids"] and c != name_id
                   and (c in targets or item["context_id"] in places and "table_id" not in (
                       item.get("location") or {}) and key(c) > key(name_id) and free(c))),
                  key=key)


def _label(data, group, cid):
    if (prop := group["targets"].get(cid)) in _LABELS:
        return _LABELS[prop]
    before = (data["catalog"]["candidates"][cid].get("slot_context") or {}).get("before")
    label = re.sub(r"(?<=\w{3})\.$", "", printed(before).strip(" _,;:"))
    return label[:1].upper() + label[1:] if label else "Dato della riga"


def box(data, group):
    """The slots of the block as public data, without a value: it depends on the person."""
    from app.compilation_card_company import proposed
    from app.compilation_conversation import fields

    known, company = fields(data), proposed(data, group["name_id"])
    return [{"id": cid, "etichetta": _label(data, group, cid), "valore": None, "fonte": None,
             "alternative": [], "motivo": "societa" if cid in company else
             "scartato" if known.get(cid, {}).get("validation_errors") else "assente"}
            for cid in block(data, group)]


def target_fields(data):
    """FORM metadata of the slots of the block that the analysis left unnamed, so that a value
    typed by the USER has a destination. A refused proposal stays refused and recorded."""
    from app.compilation_cards import enabled
    from app.compilation_source_reuse import _PROPOSAL_KEYS

    if not enabled(data) or (data.get("audit") or {}).get("version") != 12:
        return {}
    fields = {f["candidate_id"]: f for f in data["audit"].get("fields", [])}
    paragraphs = {p["id"]: p["text"] for b in data["catalog"]["blocks"] for p in b["paragraphs"]}
    result = {}
    for group in _groups(data).values():
        for cid in block(data, group):
            field = fields.get(cid)
            if not field or cid in group["targets"]:
                continue
            place = data["catalog"]["candidates"][cid]["context_id"]
            refused = {"blocked_model_proposal": {k: field.get(k) for k in (
                "validation_errors", "fact_id", "conditions")}} if field.get(
                    "validation_errors") else {}
            result[cid] = {**{k: v for k, v in field.items() if k not in _PROPOSAL_KEYS},
                           **refused, "label": field.get("label") or _label(data, group, cid),
                           "kind": "data", "disposition": "missing", "conditions": [],
                           "form_evidence": field.get("form_evidence") or {
                               "paragraph_id": place, "quote": paragraphs[place]}}
    return result


def restore_fields(data, audit):
    """After a derivation, the slots holding a value typed by the USER keep that metadata."""
    users = (data.get("dialogue") or {}).get("user_values", {})
    prepared = {c: f for c, f in target_fields({**data, "audit": audit}).items() if c in users}
    return {**audit, "fields": [prepared.get(f["candidate_id"], f) for f in audit["fields"]]} \
        if prepared else audit


# ------------------------------------------------------------------------- persons

def _plain_name(name):
    from app.compilation_person_cards import HONORIFIC

    return re.sub(rf"^(?:{HONORIFIC}\s*){{1,2}}", "", name, flags=re.I).strip()


def _role(roles):
    from app.compilation_person_cards import ROLES, roles_in

    names = list(dict.fromkeys(ROLES[key][0] for role in roles for key, *_ in roles_in(
        role["text"])))
    return " e ".join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""


def persons(data, layout, project_id, sources):
    """{name slot: [person]}: the persons of the sources with a role valid today or at the date
    the USER stated, whoever may represent the operator first."""
    from app.compilation_global import _allowed_sources
    from app.compilation_person_cards import (
        REPRESENTATION,
        cards,
        person,
        reference_date,
        valid_roles,
    )
    from app.compilation_user_extraction import simple_name

    allowed = _allowed_sources(project_id, sources)
    corpus, reference = list(allowed.values()), reference_date(data)
    names = {}
    for source in corpus:
        for card in cards(source):
            names.setdefault(card["key"], card["name"])
    found = []
    for key, name in names.items():
        card, plain = person(corpus, name), _plain_name(name)
        roles = sorted(valid_roles(card, reference) if card else [],
                       key=lambda r: not set(r["roles"]) & REPRESENTATION)
        if not roles or not simple_name(plain):
            continue
        source = allowed.get(roles[0]["chunk_id"], {})
        found.append((not set(roles[0]["roles"]) & REPRESENTATION, {
            "id": PERSON + re.sub(r"\W+", "_", key), "etichetta": plain,
            "dettaglio": _role(roles),
            "fonte": {"nome": source.get("source_name", ""), "citazione": roles[0]["quote"][:300]}
        }))
    found = [entry for _, entry in sorted(found, key=lambda item: item[0])]
    return {name_id: [{**entry, "valori": _values(data, layout, project_id, allowed, group,
                                                  entry["etichetta"])} for entry in found]
            for name_id, group in _groups(data).items()}


def _values(data, layout, project_id, sources, group, name):
    """What the derivation writes in the block if this person signs, with its source."""
    from app.compilation_cards import _source
    from app.compilation_source_reuse import _reuse_labelled, signatory_fields

    name_id, members = group["name_id"], set(group["targets"]) | {group["name_id"]}
    dialogue = data.get("dialogue") or {}
    said = {"provenance": "USER", "value": name, "user_quote": name}
    simulated = {**data, "dialogue": {
        **dialogue, "user_values": {**{c: v for c, v in dialogue.get(
            "user_values", {}).items() if c not in members}, name_id: said},
        "answers": {**{k: a for k, a in dialogue.get("answers", {}).items()
                       if k.removeprefix("field:") not in members},
                    "field:" + name_id: {**said, "action": "VALUE"}}}}
    fields = {f["candidate_id"]: f for f in data["audit"]["fields"]}
    for cid in members:  # The data of the person chosen before say nothing about this one.
        if fields.get(cid, {}).get("source_reuse"):
            fields[cid] = {k: fields[cid].get(k) for k in ("candidate_id", "conditions")} | {
                "validation": "REVIEW_REQUIRED"}
    base = {**simulated, "audit": {**data["audit"], "fields": list(fields.values())}}
    fields.update({c: f for c, f in signatory_fields(base).items() if c == name_id})
    _reuse_labelled(base, base["audit"], fields, layout, project_id, sources)
    return {cid: {"valore": fields[cid].get("proposed_value", fields[cid].get("value")),
                  "fonte": _source(fields[cid].get("source_evidence"))}
            for cid in group["targets"]
            if cid != name_id and _documented(fields.get(cid, {})) and isinstance(
                fields[cid].get("proposed_value", fields[cid].get("value")), str)}


# ------------------------------------------------------------------------- the answer

def read(data, group, shown, answer):
    """(name, [(slot, value or None)]): the person, and only what the USER changed or added.

    A value left as the box showed it keeps its source; an emptied one is left empty."""
    from app.compilation_cards import _date

    if answer.id_opzione:
        option = next((o for o in shown["opzioni"]
                       if o["id"] == answer.id_opzione and o["id"] != OTHER), None)
        if option is None:
            raise ValueError("Scrivi nome e cognome della persona" if answer.id_opzione == OTHER
                             else "Persona non più presente nelle fonti: aggiorna la scheda")
        name, known = option["etichetta"], option["valori"]
    else:
        name, known = " ".join((answer.valore or "").split()), {}
    labels = {c["id"]: c["etichetta"] for c in shown["campi"]}
    changed = []
    for cid, typed in (answer.campi or {}).items():
        if cid not in labels:
            raise ValueError("Campo non previsto da questa domanda")
        value, before = typed.strip(), (known.get(cid) or {}).get("valore")
        if value == (before or ""):
            continue
        if value and group["targets"].get(cid) == "date" and (value := _date(value)) is None:
            raise ValueError(f"{labels[cid]}: scrivi giorno/mese/anno, per esempio 15/10/1980")
        changed.append((cid, value or None))
    return name, changed
