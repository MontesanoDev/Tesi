"""v7: a voice of the FORM with one box, outside any recognized group (ADR-30).

The analysis does not always recognize the options of a list as one group. A line with one box is
then asked alone, and the card says before the click what each answer does: Yes ticks that box and
writes the datum linked to it, No does neither. The tick is an ADR-26 decision, bound to the very
answer and made again at every derivation: without that answer, or once its scope changed, there
is no tick. A line that declares or commits to something is never a voice: it keeps its own
authorization, and its box stays as it is.

Several voices of one printed list may all be true, or exclude each other: the FORM does not say
it in a way that can be checked. The USER is told and confirms; nothing is chosen here.
"""

import re

from app.compilation_card_signer import WITH
from app.compilation_card_text import BLANK, printed

BOX = "casella"  # In a question and in its receipt: the box a Yes ticks.
MARK = "voce"  # In a USER value: ticked by the answer to a voice.
_LINK = re.compile(r"^\W*(?:oppure|ovvero|o|e|e/o)?\W*$", re.I)


# ------------------------------------------------------------------------- the voices of the FORM

def _label(paragraph):
    return re.sub(rf"(?:\s*{BLANK})+$", "", printed(paragraph["text"]).rstrip(" ;:.")).rstrip(
        " ;:.")


def _read_lists(data):
    """[[(paragraph, box)]]: the consecutive single-box lines of the FORM, list by list.

    Empty lines, «oppure» and lines that hold slots do not end a list; plain text, a heading, a
    line with several boxes and another table do."""
    candidates, writable = data["catalog"]["candidates"], set(data["writable_ids"])
    boxes = {}
    for cid, c in candidates.items():
        if c["type"] == "checkbox":
            boxes.setdefault(c["context_id"], []).append(cid)
    lists, current, place = [], [], None
    for block in data["catalog"].get("blocks", []):
        for paragraph in block.get("paragraphs", []):
            own = boxes.get(paragraph["id"], [])
            if len(own) == 1:
                table = (candidates[own[0]].get("location") or {}).get("table_id")
                if current and table != place:
                    lists.append(current)
                    current = []
                place = table
                current.append((paragraph["id"], own[0] if own[0] in writable else None))
            elif own or not (_LINK.match(paragraph["text"]) or paragraph.get("text_with_fields")):
                lists.append(current)
                current = []
    return [found for found in [*lists, current] if found]


def _lists(data):
    from app.compilation_cards import form_fact

    return form_fact(data, "single_boxes", _read_lists)


def same_list(data, cid):
    """The boxes printed in the same list as this one, itself included."""
    return next(({c for _, c in found if c} for found in _lists(data)
                 if any(c == cid for _, c in found)), {cid})


def _states(data, paragraph):
    """The line, or the instruction it answers to, makes the USER state something."""
    from app import compilation_card_options as options_of

    if options_of._CLAUSE.search(paragraph["text"]) or options_of.declares(paragraph["text"]):
        return True
    paragraphs, order = options_of._layout(data)
    for above in reversed(paragraphs[:order[paragraph["id"]]]):
        if above["text"].strip() and not above.get("controls"):
            if options_of.declares(above["text"]):
                return True
            if not (above.get("text_with_fields") or _LINK.match(above["text"])):
                return False
    return False


def _read_lines(data):
    paragraphs = {p["id"]: p for b in data["catalog"].get("blocks", [])
                  for p in b.get("paragraphs", [])}
    return {pid: (cid, _label(paragraphs[pid])) for found in _lists(data) for pid, cid in found
            if cid and re.search(r"[^\W_]", _label(paragraphs[pid]))
            and not _states(data, paragraphs[pid])}


def usable(group):
    """A group in which the USER can choose."""
    return group.get("validation") == "GROUNDED_GROUP" and (
        group.get("selection") != "unknown" or group.get("origin") == "FORM_capacity_choice")


def _grouped(data):
    return {cid for g in (data.get("audit") or {}).get("choice_groups", {}).values()
            if usable(g) for cid in g.get("options", {})}


def lines(data):
    """{paragraph: (box, label)} of the voices: one box, a name, nothing declared, no group."""
    from app.compilation_cards import form_fact

    grouped = _grouped(data)
    return {pid: found for pid, found in form_fact(data, "voices", _read_lines).items()
            if found[0] not in grouped}


# ------------------------------------------------------------------------- one question each

def _elsewhere(data, cid, pid):
    """A condition of the box that its own line does not state and that nobody settled yet."""
    field = next((f for f in data["audit"].get("fields", []) if f["candidate_id"] == cid), {})
    conditions = data["audit"].get("conditions", {})
    answers = (data.get("dialogue") or {}).get("answers", {})
    return any(conditions.get(c, {}).get("result", "unknown") != "true"
               and answers.get("condition:" + c, {}).get("applies") is not True
               and (conditions.get(c, {}).get("form_evidence") or {}).get("paragraph_id") != pid
               for c in field.get("conditions", []))


def _line_of(data, q):
    from app.compilation_cards import _paragraph_of

    return _paragraph_of(data, q) if q["kind"] == "applicability" and q["key"].startswith(
        ("authorization:", "condition:")) else None


def join(data, questions):
    """One question for each voice: whatever is open about its line has the same answer.

    The authorization speaks for all, because its receipt is bound to the values shown; what
    each of the others covers stays its own (`altre`)."""
    known, voices = lines(data), {}
    for q in questions:
        pid = _line_of(data, q)
        if pid in known and not _elsewhere(data, known[pid][0], pid):
            voices.setdefault(pid, []).append(q)
    first = {}
    for pid, asked in voices.items():
        main = next((q for q in asked if q.get("authorization")), asked[0])
        ids = list(dict.fromkeys(c for q in asked for c in q["field_ids"]
                                 if c != known[pid][0]))
        first[id(asked[0])] = {**main, BOX: known[pid][0], "label": known[pid][1],
                               "proprie": main["field_ids"], "altre": [
                                   q for q in asked if q is not main],
                               "field_ids": ids, "impact": len(ids)}
    joined = {id(q) for asked in voices.values() for q in asked}
    return [first.get(id(q), q) for q in questions if id(q) in first or id(q) not in joined]


def left_empty(data, q):
    """A yes to this question leaves a box of its line empty: the USER is told."""
    if q.get(BOX) or not (pid := _line_of(data, q)):
        return False
    grouped, users = _grouped(data), (data.get("dialogue") or {}).get("user_values", {})
    return any(c["type"] == "checkbox" and c.get("context_id") == pid and cid not in grouped
               and users.get(cid, {}).get("value") is not True
               for cid, c in data["catalog"]["candidates"].items())


# ------------------------------------------------------------------------- the tick

def own_answers(data):
    """The datum of a voice waits for the Yes to that voice: the answer to another line, even
    about the same company, does not speak for it."""
    conditions = data["audit"].get("conditions", {})
    known, answers = lines(data), data["dialogue"].get("answers", {})

    def line(slot):
        item = conditions.get(slot.removeprefix("condition:"), {})
        return (item.get("form_evidence") or {}).get("paragraph_id")

    for slot in [k for k, a in answers.items() if k.startswith("condition:")
                 and a.get("implied_by") and line(k) in known
                 and line(a["implied_by"]) != line(k)]:
        del answers[slot]


def _receipts(data):
    """The answers that say Yes to a voice: never a copy or a consequence of one of them."""
    return {k: a for k, a in data["dialogue"].get("answers", {}).items()
            if a.get(BOX) and a.get("provenance") == "USER" and a.get("applies") is True
            and not any(a.get(x) for x in ("implied_by", "condition_group", "same_clause_as",
                                           WITH))}


def _stands(data, key, receipt):
    """The Yes still covers the clause and the values it was given for."""
    from app.compilation_procedural_consent import accepted, requirements
    from app.compilation_scope_review import valid_receipt

    if key.startswith("authorization:"):
        return any(accepted(data, r) for r in requirements(data) if r["key"] == key)
    covered = [c for c in receipt.get("affected_fields") or [] if c != receipt[BOX]]
    return bool(covered) and valid_receipt(data, key, receipt, covered[0])


def settle(data):
    """Tick the box of every Yes that still stands, and no other."""
    from app.compilation_user_decisions import decision_field, imply_clause

    dialogue, audit = data["dialogue"], data["audit"]
    answers, users = dialogue.setdefault("answers", {}), dialogue.setdefault("user_values", {})
    for cid in [c for c, v in users.items() if v.get(MARK)]:
        users.pop(cid)
        answers.pop("field:" + cid, None)
    known = {cid: pid for pid, (cid, _) in lines(data).items()}
    text = {p["id"]: p["text"] for b in data["catalog"]["blocks"] for p in b["paragraphs"]}
    for key, receipt in _receipts(data).items():
        cid, before, implied = receipt[BOX], audit["fields"], []
        receipt.update(write_authorized=False, written_fields={})
        if cid not in known or cid in users:
            continue
        clause = [{"paragraph_id": known[cid], "quote": text[known[cid]]}]
        field = decision_field(data, cid, {"label": receipt["label"], "form_evidence": clause})
        if field is None:
            continue
        audit["fields"] = [field if f["candidate_id"] == cid else f for f in before]
        if _stands(data, key, receipt):
            implied = imply_clause(data, {"form_evidence": clause}, {**receipt, "key": key})
            if _cover(data, cid, field):
                _tick(data, key, receipt, cid, field, clause)
                continue
        audit["fields"] = before
        for c in implied:
            answers.pop("condition:" + c, None)


def _cover(data, cid, field):
    """The conditions the USER already confirmed cover the box too; one that is still open, or
    whose proof no longer holds, keeps it empty."""
    from app.compilation_scope_review import proof, target, valid_receipt

    answers, conditions = data["dialogue"]["answers"], data["audit"].get("conditions", {})
    extended = {}
    for c in field.get("conditions", []):
        slot, receipt = "condition:" + c, answers.get("condition:" + c, {})
        if conditions.get(c, {}).get("result") == "true" and not receipt:
            continue
        ids = receipt.get("affected_fields") or []
        if receipt.get("applies") is not True or not ids or not valid_receipt(
                data, slot, receipt, ids[0]):
            return False
        if cid not in ids:
            extended[slot] = [*ids, cid]
    for slot, ids in extended.items():
        answers[slot].update(affected_fields=ids, scope_validation=proof(
            target(data, slot, ids), answers[slot]))
    return True


def _tick(data, key, receipt, cid, field, clause):
    from app.compilation_scope_review import scope_receipt

    quote, dialogue = receipt["user_quote"], data["dialogue"]
    said = {"value": True, "user_quote": quote, "provenance": "USER", "label": field["label"],
            "origin": "decision", "decision_key": key, "assent_quote": quote}
    receipt.update(write_authorized=True, written_fields={cid: True}, form_evidence=clause)
    if cid not in receipt["affected_fields"]:  # An authorization, whose proof is its own scope.
        receipt["affected_fields"] = [*receipt["affected_fields"], cid]
    dialogue["answers"]["field:" + cid] = {
        **said, "action": "VALUE", "ambiguity_check": receipt.get("ambiguity_check"),
        **scope_receipt(data, "field:" + cid, [cid], {
            "action": "VALUE", "user_quote": quote, "value": True})}
    dialogue["user_values"][cid] = {**said, MARK: True}


def release(data, audit):
    """A group the analysis could not validate does not hold a box the USER ticked alone: it
    would refuse the whole draft. It stays in the audit among the replaced ones."""
    users = (data.get("dialogue") or {}).get("user_values", {})
    ticked = {cid for cid, v in users.items() if v.get(MARK)}
    held = {gid: g for gid, g in audit.get("choice_groups", {}).items()
            if not usable(g) and ticked & set(g.get("options") or {})}
    if not held:
        return audit
    return {**audit, "choice_groups": {k: g for k, g in audit["choice_groups"].items()
                                       if k not in held},
            "replaced_choice_groups": {**audit.get("replaced_choice_groups", {}), **held},
            "fields": [{k: v for k, v in f.items() if k != "choice_group_id"}
                       if f.get("choice_group_id") in held else f for f in audit["fields"]]}


# ------------------------------------------------------------------------- several of one list

def to_confirm(data, marks):
    """{question: [box]}: the other boxes of the same list that are, or would be, ticked.

    `marks`: {question: boxes its answer ticks}. Only if a voice is among them: inside a
    recognized group its own rule decides."""
    voices = {cid for cid, _ in lines(data).values()}
    given = {cid for cid, v in data["dialogue"].get("user_values", {}).items()
             if v.get("value") is True}
    result = {}
    for key, own in marks.items():
        near = set().union(*(same_list(data, cid) for cid in own))
        others = (given.union(*(b for k, b in marks.items() if k != key)) & near) - own
        if others and (others | own) & voices:
            result[key] = sorted(others)
    return result


def name(data, cid):
    """How the FORM names the box."""
    pid = data["catalog"]["candidates"][cid]["context_id"]
    return next(_label(p) for b in data["catalog"]["blocks"] for p in b["paragraphs"]
                if p["id"] == pid)
