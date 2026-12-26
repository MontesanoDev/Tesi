"""ADR-18: place and date of the signature are asked and written from the USER reply.

A destination is recognized only from the label printed beside its own slot: the words
between the previous slot (or the paragraph start) and this one or, in a label/value table
row, the row's label cell. The label must name a date, a place and a date, or a usual
variant of them; a place alone counts only in the same paragraph as a date. An unlabelled
slot counts as the place only when the next slot is labelled «lì» or «addì». Nothing here
depends on the wording of a particular form.

Recognized slots become FORM-owned value fields, asked like any other missing value and
written only from a guarded literal USER reply. Before the generic revision the place and
date were a decision recorded without writing (ADR-15, rule B).
"""

import re

MARKER = re.compile(r"\[\[([^\]]+)\]\]")
PLACE = r"(?:luogo|localit[aà])"
SEPARATOR = r"\s*(?:e|,|/|-)?\s*"
PLACE_AND_DATE = re.compile(rf"{PLACE}{SEPARATOR}data|data{SEPARATOR}{PLACE}")
DATE = re.compile(r"data(?: (?:della|di) (?:firma|sottoscrizione|compilazione))?|l[iì]|add[iì]")
LABELS = {"place_date": "Luogo e data", "date": "Data", "place": "Luogo"}


def enabled(data):
    from app.compilation_profile import generic

    return generic(data)


def _clean(text):
    text = re.sub(r"[_.…:;()\[\]«»\"]+", " ", text or "")
    return " ".join(text.casefold().split()).strip(" ,-/")


def _kind(label):
    if PLACE_AND_DATE.fullmatch(label):
        return "place_date"
    if DATE.fullmatch(label):
        return "date"
    if re.fullmatch(PLACE, label):
        return "place"
    return None


def destinations(catalog):
    """{candidate_id: (kind, paragraph)} for slots whose own label names place or date."""
    paragraphs = {p["id"]: p for b in catalog.get("blocks", []) for p in b["paragraphs"]}
    candidates = catalog.get("candidates", {})
    result = {}
    for paragraph in paragraphs.values():
        text = paragraph.get("text_with_fields")
        if not text:
            continue
        parts = MARKER.split(text)  # [before, id, between, id, ..., after]
        slots = [(parts[i], _clean(parts[i - 1]), _clean(parts[i + 1]))
                 for i in range(1, len(parts), 2)]
        kinds = [_kind(label) for _, label, _ in slots]
        for index, (cid, label, after) in enumerate(slots):
            if candidates.get(cid, {}).get("type") != "text":
                continue
            kind = kinds[index]
            following = slots[index + 1][1] if index + 1 < len(slots) else None
            if kind is None and not label and following in {"lì", "li", "addì", "addi"}:
                kind = "place"
            if kind == "place" and "date" not in kinds[index + 1:] + kinds[:index]:
                continue
            if kind:
                result[cid] = (kind, paragraph)
    for cid, candidate in candidates.items():
        location = candidate.get("location") or {}
        if candidate.get("type") != "text" or "table_id" not in location or cid in result:
            continue
        anchors = [paragraphs[p] for p in candidate.get("anchor_paragraph_ids", [])
                   if p in paragraphs and p != candidate.get("context_id")]
        if len(anchors) == 1 and (kind := _kind(_clean(anchors[0]["text"]))) in {
                "place_date", "date"}:
            result[cid] = (kind, anchors[0])
    return result


def target_fields(data):
    """FORM-owned value fields for the recognized slots; a SOURCE proposal is left alone."""
    if not enabled(data) or (data.get("audit") or {}).get("version") != 12:
        return {}
    fields = {f["candidate_id"]: f for f in (data.get("audit") or {}).get("fields", [])}
    result = {}
    from app.compilation_cards import form_fact

    places = form_fact(data, "place_date", lambda d: destinations(d.get("catalog") or {}))
    for cid, (kind, paragraph) in places.items():
        field = fields.get(cid)
        if (not field or field.get("validation_errors")
                or field.get("validation") == "GROUNDED_PROPOSAL"
                or field.get("proposal_grounding") == "GROUNDED_PROPOSAL"
                or field.get("kind") in {"signature", "decorative", "choice", "declaration"}):
            continue
        result[cid] = {**field, "label": field.get("label") or LABELS[kind], "kind": "data",
                       "disposition": field.get("disposition") if field.get("disposition") in {
                           "missing", "review"} else "missing",
                       "place_date": kind,
                       "form_evidence": field.get("form_evidence") or {
                           "paragraph_id": paragraph["id"], "quote": paragraph["text"]}}
    return result


def restore_fields(data, audit):
    """After a revalidation, the fields holding a USER place/date keep their FORM metadata."""
    if not enabled(data):
        return audit
    users = (data.get("dialogue") or {}).get("user_values", {})
    prepared = target_fields({**data, "audit": audit})
    return {**audit, "fields": [prepared[f["candidate_id"]]
                               if f["candidate_id"] in prepared and f["candidate_id"] in users
                               else f for f in audit.get("fields", [])]}
