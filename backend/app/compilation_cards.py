"""v7: open questions as structured cards, answered in one submission without a model.

Behind the session flag `dialogo_a_schede`. A session created without it never reaches this
module. The questions are the ones of `question_pool`: this module only describes them (type,
options, FORM clause, values the answer writes), validates structured answers and hands them to
the same receipts as a chat reply (`apply_replies`). How they are worded is in
`compilation_card_text`, the alternatives and the optional boxes in `compilation_card_options`,
a box asked alone in `compilation_card_voices`, whoever signs in `compilation_card_signer` and the
data of their company in `compilation_card_company`. The USER answered the very question shown,
with its clause and its destinations, so no router or reply guard is needed; every write, scope,
condition and export gate stays the ordinary one. Free text keeps its router and guard.
"""

from __future__ import annotations

import re
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import date

from fastapi import HTTPException
from pydantic import Field

from app import compilation_card_company as company
from app import compilation_card_options as options_of
from app import compilation_card_signer as signer
from app import compilation_card_text as wording
from app import compilation_card_voices as voices
from app.compilation_card_text import BLANK
from app.compilation_chat import ClarificationReply
from app.compilation_session_models import MAX_SLOTS

FLAG = "dialogo_a_schede"
ENVIRONMENT = "MAPI_DIALOGO_A_SCHEDE"
PER_TURN = 5
EMPTY = "lascia_vuoto"
BOX = ":casella"
YES, NO = "Sì, confermo", "No"
TOPICS = {"firmatario": "Firmatario", "societa": "Società",
          "partecipazione": "Forma di partecipazione", "dichiarazioni": "Dichiarazioni",
          "incarichi": "Incarichi e preferenze", "luogo_data": "Luogo e data",
          "altri": "Altri dati"}
_DATE_LABEL = re.compile(r"\bdata\b", re.I)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


_FORM = ContextVar("form_facts", default=None)


def enabled(data):
    return (data or {}).get(FLAG) == 1


@contextmanager
def one_form():
    """While one submission is applied, facts read from the FORM text alone are read once."""
    if _FORM.get() is not None:
        yield
        return
    token = _FORM.set({})
    try:
        yield
    finally:
        _FORM.reset(token)


def form_fact(data, name, read):
    """`read(data)`, a pure function of the catalog, kept for the submission that opened
    `one_form`; every caller gets its own copy. Outside it, and without cards, just `read`."""
    memo = _FORM.get()
    if memo is None or not enabled(data):
        return read(data)
    catalog = data["catalog"]
    key = (name, id(catalog))
    if key not in memo:
        memo[key] = (catalog, read(data))  # The reference keeps the identity valid.
    return deepcopy(memo[key][1])


class CardReply(ClarificationReply):
    """The ordinary backend reply, without the four-slot limit of a routed message."""

    slot: int = Field(ge=1, le=MAX_SLOTS)


# --------------------------------------------------------------------------- open questions

def _fields(data):
    from app.compilation_conversation import fields

    return fields(data)


def _paragraphs(data):
    return {p["id"]: p for b in (data.get("catalog") or {}).get("blocks", [])
            for p in b.get("paragraphs", [])}


def _is_box(data, cid):
    return ((data.get("catalog") or {}).get("candidates") or {}).get(cid, {}).get(
        "type") == "checkbox"


def _paragraph_of(data, q):
    if q.get("authorization"):
        return q["authorization"]["form_evidence"].get("paragraph_id")
    item = (data.get("audit") or {}).get("conditions", {}).get(q.get("condition_id"), {})
    return (item.get("form_evidence") or {}).get("paragraph_id")


def _inside_authorization(data, q, authorizations):
    """A condition of the very paragraph and values a declaration already asks about: the
    declaration shows the whole clause, so its answer settles the condition too."""
    return (q["kind"] == "applicability" and q.get("condition_id") and any(
        set(q["field_ids"]) <= set(a["field_ids"]) and _paragraph_of(data, q) == _paragraph_of(
            data, a) for a in authorizations))


def _closed(data, q):
    """Nothing the answer could write: every destination was left empty or excluded already."""
    dialogue = data.get("dialogue") or {}
    excluded = set(dialogue.get("excluded_fields", {}))
    answers, known = dialogue.get("answers", {}), _fields(data)

    def shut(cid):
        return cid in excluded or any(
            receipt.get("action") in {"SKIP", "UNKNOWN", "REFUSE", "CONDITION_FALSE"}
            for c in known.get(cid, {}).get("conditions", [])
            if (receipt := answers.get("condition:" + c)))

    return bool(q["field_ids"]) and all(shut(cid) for cid in q["field_ids"])


def _split_boxes(data, pool):
    """A designation with a declaration box is two questions: the names, and the declaration.

    The box is never an effect of the names (ADR-12): it has its own closed question, also when
    the names were already given."""
    from app.compilation_user_decisions import decision_questions

    answers = (data.get("dialogue") or {}).get("answers", {})
    result = []
    for q in pool:
        boxes = [c for c in q["field_ids"] if _is_box(data, c)]
        if q.get("decision_type") != "designation" or not boxes:
            result.append(q)
            continue
        lines = [c for c in q["field_ids"] if c not in boxes]
        if lines:
            result.append({**q, "field_ids": lines, "impact": len(lines)})
        result.append(_box_question(q, boxes))
    listed = {q["key"] for q in result}
    given = {k for k, a in answers.items() if k.startswith("decision:")
             and a.get("decision_type") == "designation" and a.get("action") == "VALUE"
             and k + BOX not in answers}
    if given:
        others = {**data, "dialogue": {**data["dialogue"], "answers": {
            k: a for k, a in answers.items() if k not in given}}}
        for q in decision_questions(others):
            boxes = [c for c in q["field_ids"] if _is_box(data, c)]
            if q["key"] in given and boxes and q["key"] + BOX not in listed:
                result.append(_box_question(q, boxes))
    return [q for q in result if q["key"] not in answers]


def _box_question(q, boxes):
    return {**{k: v for k, v in q.items() if k != "details"}, "key": q["key"] + BOX,
            "decision_type": "attestation", "field_ids": boxes, "impact": len(boxes),
            "about": q["label"]}


def _unlocks(data, q, members):
    from app.compilation_conversation import branch_choice_unlocks

    if q.get("decision_type") == "preferences":
        return 0  # Recorded for the report: no destination is written.
    return max(q.get("documented", 0), branch_choice_unlocks(data, q), min(q["impact"], 3),
               len(members.get(q["field_ids"][0], ())) if q["kind"] == "value" else 0)


def open_questions(data):
    """Every question worth asking now, the ones that unlock more destinations first."""
    from app.compilation_conversation import (
        current_identity_scope,
        person_groups,
        useful_questions,
        user_topic,
    )
    from app.compilation_global_dialogue import question_pool

    if data.get("phase") != "REVIEW" or not data.get("audit"):
        return []
    pool = question_pool(data)
    useful = {q["key"] for q in useful_questions(data, pool)}
    authorizations = [q for q in pool if q.get("authorization")]
    keys, lines = {q["key"] for q in pool}, options_of.lines_of_options(data)
    alone = voices.lines(data)  # All that is open about one of them has one answer.
    asked = [current_identity_scope(data, q) for q in pool
             if (q["key"] in useful or user_topic(data, q)) and not _closed(data, q)
             and not options_of.is_optional(data, q)
             and not options_of.covered(data, q, keys, lines)
             and (_paragraph_of(data, q) in alone
                  or not _inside_authorization(data, q, authorizations))]
    members = person_groups(data)
    asked = [{**q, "unlocks": _unlocks(data, q, members)} for q in _split_boxes(
        data, voices.join(data, asked))]
    asked.extend(company.questions(data, asked))
    order = {key: i for i, key in enumerate(_order(asked))}
    return [{**q, "slot": i} for i, q in enumerate(
        sorted(asked, key=lambda q: order[q["key"]]), 1)]


def _order(questions):
    """By destinations unlocked; a declaration box right after the names it is about."""
    ranked = sorted((q for q in questions if not q["key"].endswith(BOX)
                     or q["key"].removesuffix(BOX) not in {x["key"] for x in questions}),
                    key=lambda q: -q["unlocks"])
    boxes = {q["key"].removesuffix(BOX): q["key"] for q in questions if q["key"].endswith(BOX)}
    return [key for q in ranked for key in (
        [q["key"]] if q["key"].endswith(BOX) or q["key"] not in boxes
        else [q["key"], boxes[q["key"]]])]


# --------------------------------------------------------------------------- public description

_clean = wording.printed


def _value(field):
    value = field.get("proposed_value", field.get("value"))
    return value if isinstance(value, str) and value.strip() else None


def _source(evidence):
    proof = (evidence or [None])[0]
    return {"nome": proof["source_name"], "citazione": proof.get("quote", "")[:300]} if proof \
        else None


def _destination(data, known, cid):
    from app.compilation_global_dialogue import (
        documented_proposal,
        no_technical_ids,
        shown_label,
    )

    field = known.get(cid, {})
    label = _clean(shown_label(field, with_value=False))
    value = _value(field) if documented_proposal(field) and not _is_box(data, cid) else None
    return {"id": cid, "etichetta": label if no_technical_ids(label) else "",
            "valore": value, "fonte": _source(field.get("source_evidence")) if value else None,
            # Several documented values: chosen in a question of their own, never here.
            "alternative": [] if value else [str(a["value"]) for a in
                                             field.get("alternatives") or []]}


def _marked(paragraph):
    """The FORM text of a paragraph with its slots marked."""
    return paragraph.get("text_with_fields") or paragraph.get("text_with_choices") or paragraph.get(
        "text", "")


def _clause(data, q):
    """(text, blanks in question): the FORM text the question is about, whole, never a fragment.

    Every empty slot is a `____`, also where the FORM prints only spaces between two labels."""
    if q.get("authorization"):
        return wording.lines(q["question"].split("\n", 1)[1]), []
    if q.get("societa"):
        candidates = data["catalog"]["candidates"]
        places = list(dict.fromkeys(candidates[c]["context_id"] for c in q["field_ids"]))
        return wording.clause("\n".join(_marked(_paragraphs(data)[p]) for p in places),
                              candidates, q["field_ids"])
    paragraphs, candidates = _paragraphs(data), data["catalog"].get("candidates") or {}
    if q.get("hold_verification"):
        return ("" if q["condition"] == _hold_clause() else _clean(q["condition"])), []
    if q["kind"] == "choice":
        if options_of.is_optional(data, q):
            return options_of.heading_of(data, q["field_ids"][0]), []
        group = data["audit"]["choice_groups"].get(q["choice_group_id"], {})
        return _clean((group.get("form_evidence") or {}).get("quote") or q.get("context")), []
    item = (data.get("audit") or {}).get("conditions", {}).get(q.get("condition_id"), {})
    proofs = q["form_evidence"] if q["kind"] == "decision" else [
        _fields(data).get(q["field_ids"][0], {}).get("form_evidence") if q["kind"] == "value"
        else item.get("form_evidence")]
    parts = []
    for proof in proofs:
        paragraph = paragraphs.get((proof or {}).get("paragraph_id"))
        parts.append(_marked(paragraph) if paragraph and paragraph.get("text", "").strip()
                     else (proof or {}).get("quote") or "")
    marked = "\n".join(part for part in parts if part.strip()) or q.get("condition") or q.get(
        "context") or ""
    text, about = wording.clause(marked, candidates, q["field_ids"])
    if q["kind"] == "value" and not about:  # Its slot is a cell, or the line under its label.
        text, about = wording.after(text, about)
    if q.get("decision_type") == "designation":
        for cid in q["field_ids"]:
            if f"[[{cid}]]" not in marked:
                text, about = wording.after(text, about, own_line=True)
    return text, about


def _hold_clause():
    from app.compilation_global_dialogue import HOLD_CLAUSE

    return HOLD_CLAUSE


def _topic(data, q, known, signers):
    from app.compilation_conversation import _company_of, user_topic
    from app.compilation_signatory_form import SIGNER

    if user_topic(data, q) == ("place_date",):
        return "luogo_data"
    if _declaration(q):
        return "dichiarazioni"
    if q["kind"] == "decision":
        return "incarichi"
    if q.get("societa"):
        return "societa"
    if q.get(voices.BOX) and company.asks_form(data, q):
        return "partecipazione"
    audit = data.get("audit") or {}
    item = audit.get("conditions", {}).get(q.get("condition_id"), {})
    if q["kind"] == "choice":
        capacity = audit["choice_groups"].get(q["choice_group_id"], {}).get(
            "origin") == "FORM_capacity_choice"
        return "partecipazione" if capacity or re.search(
            r"partecip|operatore|forma|qualit", q["label"], re.I) or (
            q.get("selection") == "single" and company.asks_form(data, q)) else "altri"
    if set(q["field_ids"]) <= signers or SIGNER.search(q.get("condition") or ""):
        return "firmatario"
    if item.get("aspect") in {"participation", "legal_type", "representation"}:
        return "partecipazione"
    if any(_company_of(audit, known.get(cid, {})) for cid in q["field_ids"]):
        return "societa"
    return "altri"


def _declaration(q):
    """The USER would state, accept or undertake something: always the whole clause, one yes."""
    if q.get("authorization"):
        return (q["authorization"].get("kind") != "option_clause"
                or options_of.declares(q["authorization"].get("marked_clause")))
    return q.get("decision_type") == "attestation"


def _yes_no(q, clause):
    if _declaration(q):
        return wording.DECLARATION
    if q.get("authorization") or q.get(voices.BOX):
        return "Questa voce del modulo vale per voi?"
    if q.get("hold_verification"):
        return "Uso questi dati trovati nelle fonti?"
    if BLANK in clause:
        return "Compilo questa parte del modulo?"
    return "Questa parte del modulo vale nel vostro caso?"


def _kind(data, q, known):
    if q.get("societa"):
        return "dati"
    if q["kind"] == "applicability" or q.get("decision_type") == "attestation":
        return "si_no"
    if q["kind"] == "choice":
        single = q.get("selection") == "single" or data["audit"]["choice_groups"][
            q["choice_group_id"]].get("origin") == "FORM_capacity_choice"
        return "scelta_singola" if single else "scelta_multipla"
    if q["kind"] == "decision":
        return "testo"
    if q.get("documented_alternatives"):
        return "scelta_singola"
    if signer.group_of(data, q):
        return "persona"
    field = known.get(q["field_ids"][0], {})
    place = field.get("place_date")
    dated = place == "date" or not place and _DATE_LABEL.search(q["label"]) and not re.search(
        r"\bluogo\b|\bnascita\b.*\bluogo\b", q["label"], re.I)
    return "data" if dated else "testo"


def _written_by(data, q):
    """{option: the documented data the FORM prints beside it}: what choosing it also writes."""
    known, group = _fields(data), data["audit"]["choice_groups"][q["choice_group_id"]]
    places = {pid: cid for cid, own in options_of.regions(data, group).items() for pid in own}
    result = {}
    for cid, candidate in data["catalog"]["candidates"].items():
        option = places.get(candidate.get("context_id"))
        if option and candidate["type"] == "text" and (
                shown := _destination(data, known, cid))["valore"]:
            result.setdefault(option, []).append(shown)
    return result


def _options(data, q, kind, people=None):
    if kind in {"si_no", "dati"}:
        return [{"id": "si", "etichetta": "Sì"}, {"id": "no", "etichetta": "No"}]
    if kind == "persona":
        return [*(people or {}).get(q["field_ids"][0], []),
                {"id": signer.OTHER, "etichetta": "Altra persona"}]
    if q["kind"] == "choice":
        group = data["audit"]["choice_groups"][q["choice_group_id"]]
        applicable = group.get("applicable") if group.get(
            "origin") == "FORM_capacity_choice" else None
        under, written = options_of.under_first(group), _written_by(data, q)
        return [{"id": cid, "etichetta": _clean(option["label"]).rstrip(" ;:"),
                 **({"livello": 1} if cid in under else {}),
                 **({"dati": written[cid]} if written.get(cid) else {}),
                 **({"disponibile": False} if applicable is not None and cid not in applicable
                    else {})} for cid, option in group["options"].items()]
    if q.get("documented_alternatives"):
        field = _fields(data)[q["field_ids"][0]]
        return [{"id": f"valore_{n}", "etichetta": str(a["value"]),
                 "fonte": _source(a.get("source_evidence"))}
                for n, a in enumerate(field.get("alternatives", []), 1)]
    return []


def _label(data, q, kind, clause, known, topic, signers):
    """What is needed, in plain Italian. The label of the FORM is in the clause below it."""
    if kind == "si_no":
        return _yes_no(q, clause)
    if kind == "dati":
        return f"Uso i dati di {q['societa']} per questi campi?"
    if kind == "persona":
        return wording.SIGNER
    if q["kind"] == "decision":
        if q["decision_type"] == "designation":
            return wording.designation_question(q["label"])
        return "Quali categorie, servizi e fasce scegli?"
    if q["kind"] == "choice":
        if options_of.is_optional(data, q):
            group = data["audit"]["choice_groups"][q["choice_group_id"]]
            title = _clean(group["label"]).rstrip(" ;:.")
            return ("Quali di queste voci scegli?" if title == clause.rstrip(" ;:.") else
                    f"Quali voci scegli per «{_short(title)}»?")
        return ("In quale forma partecipate?" if topic == "partecipazione"
                else "Quale di queste voci vale per voi?")
    field, cid = known.get(q["field_ids"][0], {}), q["field_ids"][0]
    before = (data["catalog"]["candidates"].get(cid, {}).get("slot_context") or {}).get("before")
    owner = " di chi firma" if cid in signers else " della società" if topic == "societa" else ""
    label = next((x for x in (field.get("label"), before, q["label"]) if x and
                  wording.value_question(x) != wording.GENERIC), q["label"])
    return wording.value_question(label, owner=owner, place=field.get("place_date"),
                                  dated=kind == "data")


def _note(data, q, kind, indicated, known, people=None):
    """What the answer does, or what the USER already said: one plain sentence."""
    if (said := indicated.get(q["key"])) and (
            q["kind"] != "decision" or q.get("decision_type") == "attestation"):
        return f"Nella richiesta hai scritto: «{_clean(said['quote'])[:200]}»."
    if kind == "dati":
        return ("Sono dati della società, non di chi firma. Li scrivo solo dopo il tuo Sì; "
                "puoi correggerli prima.")
    if voices.left_empty(data, q):
        return "Non spunto la casella di questa riga: se vale, spuntala tu nella bozza."
    if q.get("decision_type") == "preferences":
        return "Le preferenze finiscono nel report: nel modulo vanno riportate a mano."
    if kind == "persona":
        return ("" if (people or {}).get(q["field_ids"][0]) else
                "Nelle fonti non c'è nessuno con un ruolo valido oggi: scrivi tu il nome.")
    if q["kind"] == "choice" and (documented := [
            _clean(o["label"]) for cid, o in data["audit"]["choice_groups"][
                q["choice_group_id"]]["options"].items() if _proposed(known.get(cid, {}))]):
        return f"Nelle fonti risulta: «{'; '.join(documented)}»."
    if q.get("documented_alternatives"):
        return "Nelle fonti ho trovato valori diversi: scegli quale usare."
    if q.get("decision_type") == "designation":
        return "Più nomi si separano con una virgola. Non li ricavo dai ruoli aziendali."
    if check := q.get("subject_uncertain"):
        owners = " e ".join(dict.fromkeys(str(o) for o in check.get("owners", [])))
        return "Le fonti non dicono con certezza a chi si riferisce questo dato" + (
            f" ({owners})." if owners else ".")
    if q["kind"] == "value" and known.get(q["field_ids"][0], {}).get(
            "place_date") == "place_date":
        return f"Servono luogo e data, per esempio: Roma, {_today()}."
    if q["kind"] == "value" and known.get(q["field_ids"][0], {}).get("place_date") == "date":
        return "La scrivo nel modulo solo dopo la tua conferma."
    if (q.get("hold_verification") or {}).get("contrary"):
        return f"Un'altra fonte riporta «{_clean(q['hold_verification']['contrary'])[:200]}»."
    return ""


def _today():
    return date.today().strftime("%d/%m/%Y")


def _proposed(field):
    from app.compilation_global_dialogue import documented_proposal

    return documented_proposal(field) and field.get("proposed_value", field.get("value")) is True


def describe(data, q, *, known=None, indicated=None, signers=None, people=None):
    """One question as public data: no session-internal names, no provider text."""
    known = _fields(data) if known is None else known
    signers = _signers(data) if signers is None else signers
    kind = _kind(data, q, known)
    clause, about = _clause(data, q)
    destinations = [] if q.get("decision_type") == "preferences" else signer.box(
        data, signer.group_of(data, q)) if kind == "persona" else company.fields(
        q) if kind == "dati" else [_destination(data, known, cid) for cid in q["field_ids"]]
    declaration, topic = _declaration(q), _topic(data, q, known, signers)
    proposed = None
    if kind == "data" and known.get(q["field_ids"][0], {}).get("place_date") == "date":
        proposed = {"valore": _today(), "fonte": None, "etichetta": "Proposta: oggi"}
    if q["kind"] == "decision" and not declaration and (said := (indicated or {}).get(q["key"])):
        proposed = {"valore": _clean(said["quote"])[:1500],
                    "fonte": {"nome": "La tua richiesta", "citazione": ""}}
    if check := q.get("subject_uncertain"):
        proposed = {"valore": str(check.get("value") or ""), "fonte": _source(
            known.get(q["field_ids"][0], {}).get("source_evidence")) or (
            {"nome": "", "citazione": _clean(check.get("quote"))[:300]}
            if check.get("quote") else None)}
    return {"id": q["key"], "tipo": kind, "argomento": topic,
            "etichetta": _label(data, q, kind, clause, known, topic, signers),
            "clausola": clause, "spazi": about,
            "opzioni": _options(data, q, kind, people), "campi": destinations,
            "proposto": proposed if proposed and proposed["valore"] else None,
            "dichiarazione": declaration,
            "nota": _note(data, q, kind, indicated or {}, known, people),
            **({"casella": {"id": q[voices.BOX], "etichetta": q["label"]}}
               if q.get(voices.BOX) else {}),
            "sblocca": q.get("unlocks", len(q["field_ids"]))}


def _signers(data):
    from app.compilation_conversation import person_groups, signer_names

    groups = person_groups(data)
    return {cid for name in signer_names(data) for cid in {name, *groups.get(name, ())}}


def describe_all(data, questions, people=None):
    from app.compilation_global_dialogue import indicated_decisions

    known, signers = _fields(data), _signers(data)
    indicated = indicated_decisions(data, questions)
    shown = [describe(data, q, known=known, indicated=indicated, signers=signers, people=people)
             for q in questions]

    def asks(d):
        return d["etichetta"], d["clausola"], tuple(d["spazi"])

    same = Counter(asks(d) for d in shown if d["tipo"] != "si_no")
    seen = Counter()
    for d in shown:  # Two rows of a table asking the same thing are told apart.
        if same[key := asks(d)] > 1 and d["tipo"] != "si_no":
            seen[key] += 1
            d["etichetta"] = f"{d['etichetta']} ({seen[key]} di {same[key]})"
    return shown


# --------------------------------------------------------------------------- answers given

def _given(data):
    """The USER's own decisions, in order: no copy, consequence or backend closure."""
    dialogue = data.get("dialogue") or {}
    return {k: a for k, a in dialogue.get("answers", {}).items()
            if a.get("provenance") == "USER" and not a.get("implied_by")
            and not a.get("condition_group") and not a.get("same_clause_as")
            and not a.get(signer.WITH) and a.get("origin") != "decision"
            and a.get("action") != "REOPEN"}


def _condition_question(data, key, receipt):
    """A clause already decided, asked again only when the USER reopens it."""
    item = (data.get("audit") or {}).get("conditions", {}).get(key.removeprefix("condition:"))
    if not key.startswith("condition:") or not item or not item.get("form_evidence"):
        return None
    c = key.removeprefix("condition:")
    ids = [f["candidate_id"] for f in data["audit"]["fields"] if c in f.get("conditions", [])]
    ids = ids or list(receipt.get("affected_fields") or [])
    quote = item["form_evidence"]["quote"]
    return ids and {"key": key, "kind": "applicability", "condition_id": c, "condition_ids": [c],
                    "label": item.get("reason") or quote, "condition": quote, "context": quote,
                    "field_ids": ids, "impact": len(ids), "alternatives": []}


def _answer_text(data, key, a):
    if a.get("action") in {"SKIP", "UNKNOWN", "REFUSE"}:
        return "No" if a.get("risposta", {}).get("id_opzione") == "no" else "Lasciato vuoto"
    if a["action"] in {"CONDITION_TRUE", "CONDITION_FALSE"}:
        return "Sì" if a["action"] == "CONDITION_TRUE" else "No"
    if key.startswith("choice:"):
        group = data["audit"].get("choice_groups", {}).get(key.removeprefix("choice:"), {})
        labels = [o["label"] for o in (group.get("options") or {}).values()]
        chosen = [_short(labels[i - 1]).rstrip(" ;:.") for i in a.get("selected_options") or []
                  if 1 <= i <= len(labels)]
        return "; ".join(chosen) or "Nessuna voce"
    return _clean(a.get("value"))


def _choice_made(question, a):
    """What the USER chose and typed, to change one thing without answering again from scratch."""
    if (question or {}).get("tipo") == "dati":  # What was corrected, never the yes itself.
        return {"campi": (a.get("risposta") or {}).get("campi") or {}}
    if (question or {}).get("tipo") != "persona" or a.get("action") != "VALUE":
        return None
    if a.get("origin") == "scheda":
        return a.get("risposta")
    person = next((o["id"] for o in question["opzioni"] if o["etichetta"] == a.get("value")), None)
    return {"id_opzione": person} if person else {"valore": a.get("value")}


def answered(data, people=None):
    """The summary of the decisions taken, each with the question to change it."""
    from app.compilation_conversation import targets

    given, lines = _given(data), options_of.lines_of_options(data)
    # The choice of an option says it all: its lines, answered one by one, are not listed again.
    said = {k for gid in {gid for gid, _ in lines.values()} if "choice:" + gid in given
            for k in options_of.said_line_by_line(data, gid)}
    given = {k: a for k, a in given.items() if k not in said}
    if not given:
        return []
    missing = [k for k, a in given.items() if not a.get("domanda")]
    known, signers = _fields(data), _signers(data)
    available = {**{k: q for k in given if (q := _condition_question(data, k, given[k]))},
                 **{q["key"]: q for q in targets(data)}} if missing else {}
    result = []
    for key, a in given.items():
        question = a.get("domanda") or (describe(
            data, available[key], known=known, signers=signers, people=people)
            if key in available else None)
        origin = {"initial_request": "richiesta", "scheda": "scheda"}.get(a.get("origin"), "chat")
        label = (question or {}).get("etichetta") or _clean(a.get("label"))
        clause = (question or {}).get("clausola") or _clean(a.get("form_clause"))
        result.append({"id": key, "etichetta": label, "clausola": clause,
                       "argomento": (question or {}).get("argomento", "altri"),
                       "risposta": _answer_text(data, key, a), "origine": origin,
                       "domanda": question, "scelta": _choice_made(question, a)})
    return result


# --------------------------------------------------------------------------- session view

def progress(data, questions):
    """Where every slot of the FORM stands, each in one voice only.

    The alternatives of one group, with what the FORM prints under each, are one slot: the option
    chosen. So is a table of preferences, which only the report records. What nobody asked is
    never said to be left empty."""
    from app.compilation_global_dialogue import export_selection
    from app.compilation_global_sessions import review_fields

    dialogue, audit = data.get("dialogue") or {}, data["audit"]
    ready = {**data, "fields": review_fields(data), "dialogue": {
        **dialogue, "phase": "READY", "error": None}}
    ids, _, user_ids = export_selection({"global_compilation": ready})
    users, answers = dialogue.get("user_values", {}), dialogue.get("answers", {})
    written = set(ids) | {c for c in user_ids if users.get(c, {}).get("value") is not False}
    fields = {f["candidate_id"]: f for f in audit["fields"]}
    total = {c for c in data["writable_ids"] if fields.get(c, {}).get("kind") not in {
        "signature", "decorative"}} | written
    pending = {c for q in questions for c in [*q["field_ids"], *filter(
        None, [q.get(voices.BOX)])]}
    for q in questions:
        if group := signer.group_of(data, q):
            pending |= set(signer.block(data, group))
    declined = {k for k, a in answers.items()
                if a.get("action") in {"SKIP", "UNKNOWN", "REFUSE", "CONDITION_FALSE"}}
    empty = {c for c in dialogue.get("excluded_fields", {})} | {
        c for c, v in users.items() if v.get("value") is False} | {
        c for c, f in fields.items()
        if any("condition:" + k in declined for k in f.get("conditions", []))} | {
        c for k in declined if k.startswith(("authorization:", company.KEY))
        for c in answers[k].get("affected_fields", [])} | {
        answers[k][voices.BOX] for k in declined if answers[k].get(voices.BOX)}
    by_hand = set()
    candidates = data["catalog"]["candidates"]
    for gid, group in options_of.alternatives(data).items():
        lines = options_of.regions(data, group)
        chosen, options = options_of.chosen_option(data, gid), set(group["options"])
        inside = {c for c, item in candidates.items() for cid, own in lines.items()
                  if item.get("context_id") in own and cid != chosen}
        total -= ((options | inside) - {chosen or min(options)}) - written
    for q in [*questions, *({**a, "field_ids": a.get("affected_fields") or [], "given": True}
                            for a in answers.values() if a.get("decision_type") == "preferences")]:
        if q.get("decision_type") == "preferences" and q["field_ids"]:
            total -= set(q["field_ids"][1:])
            if q.get("given") and q.get("action") == "VALUE":
                by_hand.add(q["field_ids"][0])
    unasked = {c for c in total if _is_box(data, c) or any(
        audit["conditions"].get(k, {}).get("result", "unknown") == "unknown"
        and answers.get("condition:" + k, {}).get("applies") is not True
        for k in fields.get(c, {}).get("conditions", []))}
    counts, seen = {}, set()
    for name, members in (("compilati", written), ("da_decidere", pending), ("a_mano", by_hand),
                          ("lasciati_vuoti", empty), ("non_chiesti", unasked),
                          ("senza_dato", total)):
        counts[name] = len((members & total) - seen)
        seen |= members & total
    return {**counts, "totale": len(total)}


def refresh_view(data, people=None):
    """Everything the card shows, stored with the state that produced it."""
    questions = open_questions(data)
    shown = describe_all(data, questions, people)
    dialogue, known = data.setdefault("dialogue", {}), _fields(data)
    dialogue["schede"] = {
        "domande": shown[:PER_TURN], "altre": max(0, len(shown) - PER_TURN),
        "facoltative": describe_all(data, options_of.optional_questions(data)),
        "argomenti": TOPICS, "risposte": answered(data, people),
        "avanzamento": progress(data, questions),
        "nuovi": [d for cid in dialogue.get("reviewed_by_answer", [])
                  if cid not in dialogue.get("excluded_fields", {}) and (
                      d := _destination(data, known, cid))["valore"]]}
    return questions


def unrouted_notice(data, sentences):
    """A part of a free message that no question or field could take."""
    accepted = ((data.get("dialogue") or {}).get("latest_turn") or {}).get("accepted", [])
    return (("Risposte registrate. " if accepted else "")
            + f"Non ho capito «{_short(sentences[0])}»: usa la scheda o indica il campo.")


def draft_message(written):
    return ("La bozza è pronta. I campi senza risposta o senza una fonte verificata restano vuoti."
            if written else "La bozza è pronta, ma senza valori inseriti.")


def reviewed(data):
    """The model already reviewed the proposals of the analysis: no further call is needed."""
    from app.compilation_global_dialogue import _review_window

    dialogue = data.get("dialogue") or {}
    return ("reviewed_candidate_fingerprints" in dialogue and not dialogue.get("error")
            and (dialogue.get("narration_recovery") or {}).get("mode") != "degraded"
            and not _review_window(data))


def text(data, questions, *, first=False):
    """At most two plain sentences, and nothing the card already says."""
    end = ("Rispondi nella scheda, oppure scrivimi qui." if questions else
           "Non ho altre domande: puoi scaricare la bozza.")
    dialogue = data.get("dialogue") or {}
    if (dialogue.get("narration_recovery") or {}).get("mode") == "degraded":
        return (f"Non ho finito di controllare i dati trovati: chiedimi di riprovare. {end}")
    if first:
        return f"Ho letto il modulo e le fonti. {end}"
    refused = (dialogue.get("latest_turn") or {}).get("unaccepted", [])
    if refused:
        name = _short(refused[0].get("label") or "questo punto")
        return (f"Non ho usato la risposta su «{name}»: indicala nella scheda "
                "o riscrivila con più precisione.")
    accepted = (dialogue.get("latest_turn") or {}).get("accepted", [])
    return f"{'Risposte registrate.' if accepted else 'Riprendiamo da qui.'} {end}"


def _short(value, limit=90):
    from app.compilation_global_dialogue import short_form_text

    return short_form_text(_clean(value), limit) or "questo punto"


def chat_question(data, questions):
    """The questions a free message may answer: the router accepts four, the card has them all.

    Text of the backend; an authorization keeps the exact question its receipt is bound to."""
    from app.compilation_global_dialogue import (
        _alternatives_question,
        _subject_question,
        clause_confirmation,
        destinations_about,
        question_pool,
    )

    pool = {q["key"]: q for q in question_pool(data)}
    slots = []
    for q in questions:
        key = q["key"].removesuffix(BOX)
        entry = pool.get(key)
        if entry is None or any(s["key"] == key for s in slots):
            continue
        shown = {}
        if entry.get("authorization") or entry["kind"] == "decision":
            asked = entry["question"]
        elif entry["kind"] == "applicability":
            about = destinations_about(entry)
            asked = entry.get("question") or "Confermi che " + (
                clause_confirmation(entry.get("condition")) or "questa parte si applica") + (
                about + "?")
            shown = {"destinations_shown": bool(about or entry.get("extension"))}
        else:
            # The values to choose from are in the question: «il primo» needs them in the chat too.
            known = (_alternatives_question if entry.get("documented_alternatives")
                     else _subject_question if entry.get("subject_uncertain") else lambda _: None)
            built = known({**entry, "slot": len(slots) + 1})
            asked = _numbered(entry) if entry["kind"] == "choice" else entry.get("question") or (
                built.question if built else f"Cosa scrivo in «{_clean(entry['label'])}»?")
        slots.append({**entry, "slot": len(slots) + 1, "question": asked, **shown})
        if len(slots) == 4:
            break
    return slots


def _numbered(entry):
    """The options with the number a free message may answer."""
    return "\n".join([f"Quale opzione di «{_clean(entry['label'])}» scegli? Indica il numero: "
                      "nessuna casella viene spuntata senza la tua scelta.",
                      *(f"   {n}) {_clean(option)[:110]}"
                        for n, option in enumerate(entry["alternatives"], 1))])


@one_form()
def present(data, result=None, *, first=False, people=None):
    """The dialogue after a review or an answer: message, card and the slots of the chat."""
    dialogue = {**(data.get("dialogue") or {}), **(result or {})}
    data = {**data, "phase": "REVIEW", "dialogue": dialogue}
    questions = refresh_view(data, people)
    message = text(data, questions, first=first)
    slots = chat_question(data, questions)
    dialogue.update(phase="READY", error=None, message=message, empty_export_offered=True,
                    review_pending=False, question={
                        "kind": "clarifications" if slots else "generate", "field_ids": [],
                        "slots": slots, "message": message})
    return dialogue


# --------------------------------------------------------------------------- deterministic turn

def review(data):
    """After an answer: release what it settled and keep every other hold, without a model.

    A proposal still held keeps its own question. One that became usable only now comes from the
    validated analysis or from a verified record of the person the USER chose; the card showed it
    beside the question that frees it, so the USER's answer is its review."""
    from app.compilation_global_dialogue import (
        DialoguePlan,
        _hold_updates,
        _review_candidates,
        _review_fingerprint,
        question_pool,
        reviewed_candidates,
    )

    dialogue = data["dialogue"]
    context = {"document_values": [], "role_contexts": [], "previous_answers": [],
               "applicability_contexts": []}
    dialogue.update(_hold_updates(data, [], context, DialoguePlan(message="Risposte registrate."),
                                  "scheda", question_pool(data)))
    kept = reviewed_candidates(data)
    held = set(dialogue.get("held_candidate_ids", []))
    recovery = dialogue.get("narration_recovery") or {}
    # A review the model did not complete is never replaced by an answer to something else.
    missed = set(recovery.get("unreviewed_candidate_ids", [])) - set(kept)
    fingerprints = {f["candidate_id"]: kept.get(f["candidate_id"]) or _review_fingerprint(data, f)
                    for f in _review_candidates(data) if f["candidate_id"] not in missed}
    # What this answer made usable, shown with its source right after it.
    dialogue["reviewed_by_answer"] = [c for c in fingerprints if c not in kept and c not in held]
    dialogue.update(reviewed_candidate_fingerprints=fingerprints,
                    reviewed_candidate_ids=list(fingerprints))


def same_clause(data):
    """A decided clause is never asked again: its answer follows the clause.

    The confirmation given extends to destinations derived afterwards under the same clause, and
    to the same FORM paragraph declared by another part of the analysis. A box never follows: it
    needs its own choice."""
    from app.compilation_global_dialogue import question_pool
    from app.compilation_scope_review import proof, target
    from app.compilation_source_reuse import equivalent_clause

    answers = data["dialogue"].setdefault("answers", {})
    conditions = (data.get("audit") or {}).get("conditions", {})
    decided = {}
    for key, receipt in answers.items():
        item = conditions.get(key.removeprefix("condition:")) if key.startswith(
            "condition:") else None
        if item and receipt.get("provenance") == "USER" and not receipt.get("implied_by"):
            decided.setdefault(equivalent_clause(item), (key, receipt))
    decided.pop(None, None)
    changed = False
    for q in question_pool(data):
        if q["kind"] != "applicability" or q.get("authorization") or not q.get("condition_ids"):
            continue
        for c in q["condition_ids"]:
            slot = "condition:" + c
            origin, receipt = (slot, answers[slot]) if slot in answers else decided.get(
                equivalent_clause(conditions[c]), (None, None))
            if receipt is None:
                continue
            ids = [cid for cid in q["field_ids"] if not _is_box(data, cid)]
            if not ids or slot in answers and set(ids) <= set(
                    receipt.get("affected_fields") or []) and not q.get("stale_receipt"):
                continue
            copy = {**deepcopy(receipt), "affected_fields": ids}
            if origin != slot:
                copy["same_clause_as"] = origin
            else:
                copy["extended_to"] = [x for x in ids if x not in (
                    receipt.get("affected_fields") or [])]
            if receipt.get("action") in {"CONDITION_TRUE", "CONDITION_FALSE"}:
                copy["scope_validation"] = proof(target(data, slot, ids), copy)
            answers[slot] = copy
            changed = True
    return changed


def imply_authorized(data):
    """The authorization of a declaration confirms the conditions of its own paragraph."""
    from app.compilation_procedural_consent import accepted, requirements
    from app.compilation_scope_review import proof, target

    audit, answers = data.get("audit") or {}, data["dialogue"].setdefault("answers", {})
    changed = False
    for r in requirements(data):
        receipt = answers.get(r["key"])
        if not receipt or not accepted(data, r):
            continue
        scope = r["authorization"]
        for key, item in audit.get("conditions", {}).items():
            slot = "condition:" + key
            ids = [f["candidate_id"] for f in audit["fields"] if key in f.get("conditions", [])
                   and f["candidate_id"] in scope["field_ids"]]
            if (slot in answers or not ids or item.get("result", "unknown") != "unknown"
                    or item.get("validation_errors") or (item.get("form_evidence") or {}).get(
                        "paragraph_id") != scope["form_evidence"].get("paragraph_id")):
                continue
            implied = {"action": "CONDITION_TRUE", "applies": True, "provenance": "USER",
                       "user_quote": receipt["user_quote"], "question": receipt["question"],
                       "label": item.get("reason") or item["form_evidence"]["quote"],
                       "form_clause": item["form_evidence"]["quote"],
                       "ambiguity_check": receipt.get("ambiguity_check"),
                       "implied_by": r["key"], "affected_fields": ids}
            implied["scope_validation"] = proof(target(data, slot, ids), implied)
            answers[slot] = implied
            changed = True
    return changed


def imply_decided(data):
    """A written decision keeps confirming its own clause («in case of …, the persons are:»).

    `write_decision` implies it once, but every derivation drops the implied receipts and makes
    them again from their origin: without this one the names are registered and never exported."""
    from app.compilation_user_decisions import imply_clause

    for key, receipt in list(data["dialogue"].setdefault("answers", {}).items()):
        if receipt.get("written_fields") and receipt.get("write_authorized"):
            imply_clause(data, receipt, {**receipt, "key": key.removesuffix(BOX)})


def rederive(db, row, state):
    """The audit of the current receipts, until the receipts it implies no longer change it."""
    from app import compilation_conversation as conversation
    from app import compilation_place_date as place_date
    from app import compilation_user_extraction as extraction
    from app.compilation_decision_registry import anchor_initial_receipts
    from app.compilation_global_sessions import refreshed_audit
    from app.compilation_user_decisions import restore_fields as decided

    data = state["global_compilation"]
    for _ in range(4):
        before = _receipts(data)
        data["audit"] = decided(data, place_date.restore_fields(
            data, extraction.restore_fields(data, refreshed_audit(db, row, state))))
        company.expire(data)
        anchor_initial_receipts(data)
        options_of.settle(data)
        conversation.imply_label_receipts(data)
        conversation.imply_entity_receipts(data)
        conversation.imply_branch_choices(data)
        conversation.imply_option_identity(data)
        voices.own_answers(data)
        imply_authorized(data)
        voices.settle(data)
        imply_decided(data)
        same_clause(data)
        if _receipts(data) == before:
            break


def form_fields(data, audit, layout, project_id, sources):
    """What the cards add to a derived audit: groups the FORM proves, the data of the company
    the USER confirmed, slots the USER filled."""
    if not enabled(data) or audit.get("version") != 12:
        return audit
    audit = voices.release(data, options_of.complete(data, audit))
    return signer.restore_fields(data, company.complete(data, audit, layout, project_id, sources))


def _people(db, row, data):
    """Who may sign, read from the sources only while the card may ask it."""
    from app import compilation_sessions as sessions
    from app.compilation_conversation import signer_names
    from app.compilation_global import load_document_corpus

    answers = (data.get("dialogue") or {}).get("answers", {})
    if all((answers.get("field:" + cid) or {}).get("domanda") for cid in signer_names(data)):
        return {}  # Already chosen from the card, which kept the persons it showed.
    return signer.persons(data, sessions.read_original(row), row["project_id"],
                          load_document_corpus(db, row["project_id"]))


def _receipts(data):
    dialogue = data["dialogue"]
    return ({k: (a.get("action"), a.get("applies"), a.get("scope_validation"),
                 tuple(a.get("affected_fields") or []), tuple(a.get("selected_options") or []))
             for k, a in dialogue.get("answers", {}).items()},
            {c: v.get("value") for c, v in dialogue.get("user_values", {}).items()})


def store_audit(data):
    """The re-derived audit beside the analysis, as an ordinary reply stores it."""
    from uuid import uuid4

    from app.compilation_global_sessions import _save
    from app.db import get_storage_path

    name = "review-audit-" + uuid4().hex + ".json"
    _save(get_storage_path().resolve() / data["artifact_path"] / name, data["audit"], "")
    data["review_audit_name"] = name


# --------------------------------------------------------------------------- structured answers

def withdraw(data, key):
    """Before a changed answer: the old one and only what followed from it."""
    from app.compilation_conversation import archive

    dialogue = data["dialogue"]
    answers, users = dialogue["answers"], dialogue.setdefault("user_values", {})
    pending, removed = [key], set()
    while pending:
        current = pending.pop()
        if current in removed:
            continue
        removed.add(current)
        group = current.removeprefix("choice:") if current.startswith("choice:") else None
        for cid in [c for c, v in users.items() if v.get("decision_key") == current
                    or group and v.get("choice_group_id") == group]:
            users.pop(cid)
            answers.pop("field:" + cid, None)
        pending.extend(k for k, a in answers.items() if current in {
            a.get("implied_by"), a.get("condition_group"), a.get("same_clause_as"),
            a.get(signer.WITH)})
        if current != key and answers.pop(current, None) and current.startswith("field:"):
            users.pop(current.removeprefix("field:"), None)
            dialogue.get("excluded_fields", {}).pop(current.removeprefix("field:"), None)
    archive(dialogue, key, reason="user_correction", message="Modifica dalla scheda")
    for cid, reason in list(dialogue.get("excluded_fields", {}).items()):
        if reason.get("key") in removed:
            dialogue["excluded_fields"].pop(cid)
    dialogue.get("unaccepted_attempts", {}).pop(key, None)


def _invalid(errors, confirm=None):
    raise HTTPException(422, {"message": "Alcune risposte vanno corrette. Nulla è stato salvato.",
                              "risposte": [{"id_domanda": k, "errore": v, **(
                                  {"da_confermare": confirm[k]} if k in (confirm or {}) else {})}
                                           for k, v in errors.items()]})


def _date(value):
    from app.compilation_chat import normalize_date

    try:
        return date.fromisoformat(value.strip()).strftime("%d/%m/%Y")
    except ValueError:
        return normalize_date(value)


def _reply(action, quote, **extra):
    return CardReply(slot=1, action=action, user_quote=quote, **extra)


def to_reply(data, q, shown, answer, person=None):
    """The backend reply of one structured answer; ValueError says what to correct."""
    from app.compilation_user_extraction import groups, simple_name

    reply = _reply
    options = {o["id"]: o for o in shown["opzioni"]}
    chosen = [] if person else answer.id_opzioni or (
        [answer.id_opzione] if answer.id_opzione else [])
    if chosen == [EMPTY]:
        return reply("SKIP", "Lascia vuoto")
    if chosen:
        if any(c not in options for c in chosen) or len(set(chosen)) != len(chosen):
            raise ValueError("Opzione non prevista da questa domanda")
        if len(chosen) > 1 and shown["tipo"] != "scelta_multipla":
            raise ValueError("Scegli una sola opzione")
        if any(options[c].get("disponibile") is False for c in chosen):
            raise ValueError("Opzione non disponibile con la forma di partecipazione indicata")
        if shown["tipo"] in {"si_no", "dati"}:
            if chosen == ["si"]:
                return reply("CONDITION_TRUE", YES)
            return reply("REFUSE" if q["kind"] == "decision" else "CONDITION_FALSE", NO)
        labels = "; ".join(options[c]["etichetta"] for c in chosen)
        if q["kind"] == "choice":
            if len(chosen) < (q.get("min_selected") or 1):
                raise ValueError(f"Scegli almeno {q['min_selected']} opzioni")
            order = list(options)
            return reply("VALUE", labels, value=labels, selected_options=sorted(
                order.index(c) + 1 for c in chosen))
        value = labels
    elif shown["tipo"] in {"si_no", "dati", "scelta_multipla"} or q["kind"] == "choice":
        raise ValueError("Scegli una delle opzioni")
    else:
        value = person or answer.valore.strip()
    if not value or _CONTROL.search(value):
        raise ValueError("Scrivi un valore")
    if shown["tipo"] == "data":
        value = _date(value)
        if value is None:
            raise ValueError("Scrivi la data come giorno/mese/anno, per esempio 15/10/2026")
    if q["kind"] == "value" and q["field_ids"][0] in {g["name_id"] for g in groups(data)} \
            and not simple_name(value):
        raise ValueError("Scrivi soltanto nome e cognome")
    return reply("VALUE", value, value=value)


ORDER = {"value": 0, "applicability": 1, "choice": 2, "decision": 3}


def prepare(db, row, state, submitted):
    """(slots, replies, message) of a card submission, validated before anything is written."""
    data = state["global_compilation"]
    if not enabled(data):
        raise HTTPException(409, "Questa compilazione non usa le schede")
    counts = Counter(a.id_domanda for a in submitted)
    given = _given(data)
    def askable():
        return {q["key"]: q for q in [*open_questions(data), *options_of.optional_questions(data)]}

    current, people = askable(), _people(db, row, data)
    errors = {k: "Risposta ripetuta" for k, n in counts.items() if n > 1}
    errors |= {k: "Domanda non più aperta: aggiorna la scheda" for k in counts
               if k not in current and k not in given}
    if errors:
        _invalid(errors)
    if changed := [k for k in counts if k not in current]:
        typed = {a.id_domanda for a in submitted if a.valore is not None}
        reopened = {k: q for k in changed if (q := _condition_question(data, k, given[k]))}
        signing = {"field:" + name for name in signer.names(data)}
        for key in changed:
            if key in signing or not (key.startswith("field:") and key in typed):
                withdraw(data, key)  # A new value keeps the history of the one it replaces.
        rederive(db, row, state)
        people = _people(db, row, data)
        from app.compilation_conversation import targets

        reopened = {q["key"]: q for q in voices.join(data, list(reopened.values()))}
        current = {**reopened, **{q["key"]: q for q in targets(data) if q["key"] in changed},
                   **askable()}
        errors = {k: "Per cambiare questa risposta scrivilo in chat" for k in counts
                  if k not in current}
        if errors:
            _invalid(errors)
    shown = {d["id"]: d for d in describe_all(data, [current[k] for k in counts], people)}
    ordered = sorted(submitted, key=lambda a: ORDER[current[a.id_domanda]["kind"]])
    slots, replies = {}, []

    def add(q, public, question, answer, reply, **card):
        slot = len(slots) + 1
        slots[slot] = {**q, "slot": slot, "question": question, "card": {
            "origin": "scheda", "ambiguity_check": "STRUCTURED_ANSWER", **card}}
        replies.append(reply.model_copy(update={"slot": slot}))

    read = []
    for answer in ordered:
        q, public = current[answer.id_domanda], shown[answer.id_domanda]
        try:
            person, box = None, []
            if public["tipo"] == "persona" and answer.id_opzione != EMPTY:
                person, box = signer.read(data, signer.group_of(data, q), public, answer)
            elif public["tipo"] == "dati":
                box = company.read(q, answer)
            elif answer.campi:
                raise ValueError("Questa domanda non ha altri campi")
            read.append((q, public, answer, to_reply(data, q, public, answer, person), box))
        except ValueError as exc:
            errors[answer.id_domanda] = str(exc)
    if errors:
        _invalid(errors)
    together = confirmed_together(data, read)
    for q, public, answer, reply, box in read:
        def asked(q, public=public):
            return q["question"] if q.get("authorization") else \
                f"{public['etichetta']}\n{public['clausola']}".strip()

        if q["kind"] == "choice" and reply.action == "VALUE":
            options_of.before_choice(data, q["choice_group_id"])
        said = {"domanda": public, "risposta": answer.model_dump(
            exclude_none=True, exclude={"id_domanda"})}
        if q["key"] in together:
            said["confermato_con"] = together[q["key"]]
        if q.get("societa"):
            said.update(company.receipt(q))
        if q.get(voices.BOX):
            said[voices.BOX] = q[voices.BOX]
        add({**q, "field_ids": q.get("proprie") or q["field_ids"]}, public, asked(q), answer,
            reply, **said)
        for other in q.get("altre", []):  # The same line asked twice by the analysis.
            add(other, public, asked(other), answer, reply, **{signer.WITH: q["key"]})
        names = {c["id"]: c["etichetta"] for c in public["campi"]}
        for cid, value in box:
            add({"key": "field:" + cid, "kind": "value", "field_ids": [cid], "label": names[cid],
                 "condition": "", "context": public["clausola"], "alternatives": []}, public,
                f"{names[cid]} {'della società' if q.get('societa') else 'di chi firma'}", answer,
                _reply("VALUE", value, value=value) if value else _reply("SKIP", "Lascia vuoto"),
                **{signer.WITH: q["key"]})
    return slots, replies, "\n".join(r.user_quote for r in replies)


def confirmed_together(data, read):
    """{question: other boxes} of the same list, which the USER confirmed to be true together.

    Without that confirmation nothing is stored: the FORM may want one of them only."""
    marks = {}
    for q, _, _, reply, _ in read:
        if q.get(voices.BOX) and reply.action == "CONDITION_TRUE":
            marks[q["key"]] = {q[voices.BOX]}
        elif q["kind"] == "choice" and reply.action == "VALUE":
            marks[q["key"]] = {q["field_ids"][i - 1] for i in reply.selected_options}
    together = voices.to_confirm(data, marks)
    said = {answer.id_domanda: set(answer.conferma or []) for _, _, answer, _, _ in read}
    missing = {key: [{"id": c, "etichetta": voices.name(data, c)} for c in others]
               for key, others in together.items() if not set(others) <= said[key]}
    if missing:
        _invalid({key: "Nello stesso elenco c'è un Sì anche per " + ", ".join(
            f"«{o['etichetta']}»" for o in others) + ". Valgono insieme? Confermalo, oppure "
            "cambia una delle risposte." for key, others in missing.items()}, missing)
    return together


_REASONS = {
    "Valore composto USER incompleto o senza prove SOURCE":
        "Risposta incompleta: il campo chiede più dati insieme, scrivili tutti",
    "Valore non valido per la posizione DOCX": "Valore non adatto a questo campo del modulo",
    "Scelta USER ambigua o incompatibile col gruppo attivo":
        "Scelta non compatibile con questo gruppo di opzioni",
    "Qualità non applicabile: nessuna condizione confermata la prevede":
        "Opzione non disponibile con la forma di partecipazione indicata"}


def refused(slots, errors):
    """A backend check refused an answer: nothing of the submission is stored."""
    found = {}
    for n, reason in errors.items():
        said = _REASONS.get(reason, "Valore non valido per questo campo")
        box = slots[n]["card"].get(signer.WITH)  # Shown beside the question it was typed in.
        found.setdefault(box or slots[n]["key"], []).append(
            f"{slots[n]['label']}: {said[:1].lower() + said[1:]}" if box else said)
    _invalid({key: ". ".join(reasons) for key, reasons in found.items()})


@one_form()
def finish(db, row, state, *, changed=True, accepted=()):
    """Once per message or submission: derive, review and describe what is still open."""
    from app import compilation_user_extraction as extraction

    data = state["global_compilation"]
    if changed:
        rederive(db, row, state)
        extraction.mark_usable(data, accepted)
        store_audit(data)
        review(data)
    data["dialogue"] = present(data, people=_people(db, row, data))


@one_form()
def opened(db, row, state):
    """The first card, after the model reviewed the analysis: what the FORM and the request
    already settle is derived now, so nothing already said is asked."""
    data = state["global_compilation"]
    dialogue = data.get("dialogue") or {}
    if not enabled(data) or dialogue.get("phase") != "READY" or dialogue.get("error"):
        return
    message = dialogue.get("message")
    rederive(db, row, state)
    store_audit(data)
    review(data)
    data["dialogue"]["reviewed_by_answer"] = []
    data["dialogue"] = {**present(data, people=_people(db, row, data)), "message": message}


@one_form()
def apply_cards(project_id, session_id, version, submitted):
    from app.compilation_global_dialogue import apply_replies

    return apply_replies(project_id, session_id, version, (), "", cards=submitted)[0]


@one_form()
def draft(project_id, session_id, version):
    """«Scarica bozza»: the verified data and the answers given so far, always as a draft."""
    from app import compilation_sessions as sessions
    from app.compilation_global_dialogue import export_selection
    from app.compilation_global_sessions import generate_draft
    from app.compilation_session_models import GlobalDraftRequest

    session = sessions.get_session(project_id, session_id)
    if not enabled(session.get("global_compilation")):
        raise HTTPException(409, "Questa compilazione non usa le schede")
    dialogue = session["global_compilation"].get("dialogue") or {}
    if session["global_compilation"]["phase"] != "REVIEW" or dialogue.get("phase") != "READY":
        raise HTTPException(409, "La bozza è disponibile appena finisce l'analisi")
    ids, conditions, user_ids = export_selection(session)
    return generate_draft(project_id, session_id, GlobalDraftRequest(
        version=version, candidate_ids=ids, confirmed_condition_ids=conditions,
        user_candidate_ids=user_ids, allow_unresolved=True, allow_empty=not ids and not user_ids,
        user_quote="Scarica bozza"))
