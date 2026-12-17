"""Narrow FORM-derived dialogue agenda, never a compilation/choice authorization.

Only explicit selection instructions, execution designations, attestations and
place/date labels are recognized. MODEL coverage claims do not create requests.
Unknown layouts/branches stay unresolved. A grouped receipt needs a separate
per-destination check before any value or checkbox can be exported.
"""

import hashlib
import json
import re

SHORT_LINES, SHORT_CHARS, HEAD_CHARS = 6, 400, 240


def compact_question(question, lines, entries=()):
    """The question with only the indispensable FORM lines; the full text becomes details.

    A long FORM excerpt keeps its first line (the instruction) and a count of the options or
    lines; nothing is reworded or chosen. Decisions never authorize writes either way.
    """
    lines = [line for line in lines if line.strip()]
    if len(lines) <= SHORT_LINES and sum(map(len, lines)) <= SHORT_CHARS:
        return question + "\n" + "\n".join(lines), []
    head = lines[0] if len(lines[0]) <= HEAD_CHARS else (
        lines[0][:HEAD_CHARS - 1].rsplit(" ", 1)[0] + "…")
    columns = list(dict.fromkeys(" ".join(name.split()) for _, names in entries
                                 for name in names))
    summary = (f"{len(entries)} voci, colonne: {', '.join(columns)}." if entries else
               f"Seguono altre {len(lines) - 1} righe del modulo.")
    return f"{question}\n{head}\n{summary} Il testo completo è nei dettagli.", lines


def decision_questions(data, reserved_ids=()):
    from app.compilation_profile import generic

    if (data.get("audit") or {}).get("version") != 12:
        return []
    catalog = data["catalog"]
    blocks = catalog["blocks"]
    paragraphs = [p for b in blocks for p in b["paragraphs"]]
    by_id = {p["id"]: p for p in paragraphs}
    fields = {f["candidate_id"]: f for f in data["audit"]["fields"]}
    answers = (data.get("dialogue") or {}).get("answers", {})
    users = (data.get("dialogue") or {}).get("user_values", {})
    reserved = set(reserved_ids)
    pool = []

    def available(cid, clause=()):
        field = fields.get(cid, {})
        if (cid in reserved or cid in users or "field:" + cid in answers
                or cid not in data["writable_ids"] or not field
                or field.get("proposal") is not None
                or field.get("validation") == "GROUNDED_PROPOSAL"
                or field.get("proposal_grounding") == "GROUNDED_PROPOSAL"
                or field.get("kind") in {"signature", "decorative"}):
            return False
        return all(data["audit"].get("conditions", {}).get(c, {}).get("result") == "true"
                   or answers.get("condition:" + c, {}).get("applies") is True
                   or c in clause  # v6: the decision's own clause, answered by the decision
                   for c in field.get("conditions", [])) and not any(
            data["audit"].get("conditions", {}).get(c, {}).get("result") == "false"
            or answers.get("condition:" + c, {}).get("applies") is False
            for c in field.get("conditions", []))

    def append(kind, label, ids, proofs, question, options=()):
        clause = clause_conditions(data, proofs)
        remaining = [cid for cid in ids if available(cid, clause)]
        material = [catalog.get("template_sha256"), kind, ids, proofs]
        key = "decision:" + hashlib.sha256(json.dumps(
            material, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]
        if not remaining or key in answers:
            return
        context, entries = "\n".join(p["quote"] for p in proofs), []
        if options:
            lines, previous = [proofs[0]["quote"]], None
            for option in options:
                columns = [name for cid, name in option["columns"] if cid in remaining]
                if not columns:
                    continue
                if option["table_id"] != previous:
                    lines.extend([option["title"], " | ".join(option["headers"])])
                    previous = option["table_id"]
                lines.append(option["label"] + ": " + ", ".join(columns))
                entries.append((option["label"], columns))
            context = "\n".join(lines)
        text, details = compact_question(question, context.split("\n"), entries)
        pool.append({"key": key, "kind": "decision", "decision_type": kind,
            "label": label, "field_ids": remaining, "condition": "", "context": context,
            "form_evidence": proofs, "alternatives": [], "impact": len(remaining),
            "write_authorized": False, "question": text,
            **({"details": details} if details else {})})
        reserved.update(remaining)

    def proof(p):
        return {"paragraph_id": p["id"], "quote": p["text"], "role": "form"}

    # Preference tables are grouped by their *explicit* preceding instruction.
    # They remain textual targets, not fabricated native choice groups.
    instruction, preference_ids, preference_proofs, options, gap = None, [], [], [], 0

    def flush():
        if instruction is not None:
            append("preferences", "Categorie e fasce d'incarico", preference_ids,
                   [proof(instruction), *preference_proofs],
                   "Quali categorie, servizi e fasce d'incarico scegli? Indica solo quelle "
                   "ancora aperte.",
                   options)

    for block in blocks:
        if block.get("tables") and instruction is not None:
            for table in block["tables"]:
                rows = table["rows"]
                header = [" ".join(by_id[pid]["text"] for pid in cell["paragraph_ids"])
                          for cell in rows[0]]
                if len(header) < 2 or not all(re.search(
                    r"\b(?:fascia|preferenza)\b", h, re.I) for h in header[1:]):
                    continue
                preceding = [by_id[pid] for pid in block.get("preceding_body_paragraph_ids", [])]
                title = preceding[-1] if preceding else instruction
                if proof(title) not in preference_proofs:
                    preference_proofs.append(proof(title))
                for row in rows[1:]:
                    label = " ".join(by_id[pid]["text"] for pid in row[0]["paragraph_ids"])
                    if len(row) != len(header) or not label.strip():
                        continue
                    columns = []
                    for index, cell in enumerate(row[1:], 1):
                        cid = cell["id"]
                        candidate = catalog["candidates"].get(cid, {})
                        if (candidate.get("type") != "text" or any(
                            by_id[pid]["text"].strip() for pid in cell["paragraph_ids"])):
                            continue
                        preference_ids.append(cid)
                        columns.append((cid, by_id[rows[0][index]["paragraph_ids"][0]]["text"]))
                        for pid in [*row[0]["paragraph_ids"], *rows[0][index]["paragraph_ids"]]:
                            item = proof(by_id[pid])
                            if item not in preference_proofs:
                                preference_proofs.append(item)
                    options.append({"table_id": table["id"], "title": title["text"],
                                    "headers": header[1:], "label": label, "columns": columns})
            gap = 0
            continue
        for paragraph in block["paragraphs"]:
            text = paragraph["text"]
            command = (re.search(r"\b(?:barrare|selezionare|scegliere)\b", text, re.I)
                       and re.search(r"\b(?:settor[ei]|tipologie|categorie|preferenze)\b",
                                     text, re.I))
            if command:
                flush()
                instruction, gap = paragraph, 0
                preference_ids, preference_proofs, options = [], [], []
            elif text.strip():
                gap += 1
                if paragraph.get("controls") or gap > 6:
                    flush()
                    instruction, preference_ids, preference_proofs, options = None, [], [], []
    flush()

    for index, paragraph in enumerate(paragraphs):
        text = paragraph["text"]
        ids = [cid for cid, c in catalog["candidates"].items()
               if c.get("context_id") == paragraph["id"]]
        if (paragraph.get("controls") and re.search(r"\bcorrispondono a verità\b", text, re.I)
                and not re.search(r"\bin caso di\b", text, re.I)):
            proofs = [proof(paragraph)]
            for following in paragraphs[index + 1:index + 33]:
                if (following.get("controls") or "text_with_fields" in following
                        or not following["text"].strip()):
                    break
                proofs.append(proof(following))
            append("attestation", "Dichiarazioni e attestazioni", ids, proofs,
                   "Puoi confermare espressamente queste dichiarazioni del modulo? Non le "
                   "ricavo dai dati aziendali.")
        elif (re.search(r"\bprofessionist[ai]\b", text, re.I) and (
            re.search(r"\bconferimento\b.*\bprestazione\b", text, re.I)
            or re.search(r"\bintegrazione delle prestazioni\b", text, re.I)
        )):
            # Consecutive blank lines are one decision, never separate people.
            for following in paragraphs[index + 1:index + 7]:
                if (following.get("controls") or "text_with_fields" not in following
                        or re.search(r"\w", following["text"].replace("_", ""))):
                    break
                ids.extend(cid for cid, c in catalog["candidates"].items()
                           if c.get("context_id") == following["id"] and c.get("type") == "text")
            integration = bool(re.search(r"\bintegrazione delle prestazioni\b", text, re.I))
            role = ("Professionista incaricato dell'integrazione" if integration
                    else "Professionisti esecutori")
            # Each designation names its role: two identical «Chi designi per questo incarico?»
            # followed by different FORM lines (real Minervino runs) read as one question.
            append("designation", role, ids, [proof(paragraph)],
                   f"Chi designi come {role[:1].lower() + role[1:]}? Non lo ricavo dai ruoli "
                   "aziendali.")
        elif (not generic(data) and re.match(r"\s*Luogo e data\b", text, re.I)
              and "text_with_fields" in paragraph):
            # From the generic revision the place and date are value questions (ADR-18).
            append("location_date", "Luogo e data della domanda", ids, [proof(paragraph)],
                   "Quali luogo e data indichi?")
    return pool


# v6 (ADR-26): a designation answered by the USER is written on the blank lines of its clause.

def _people_spans(value):
    """Start offsets of the persons named in a literal designation, in order."""
    from app.compilation_person_cards import PERSON_NAME, person_name

    starts = []
    for match in PERSON_NAME.finditer(value):
        begin, name = match.start(), match[0]
        # A capitalized designating verb opening the sentence is not part of the name.
        if (lead := _DESIGNATING.match(name)) and person_name(name[lead.end():]):
            begin, name = begin + lead.end(), name[lead.end():]
        if person_name(name) and (not starts or begin > starts[-1]):
            starts.append(begin)
    return starts


_DESIGNATING = re.compile(r"(?:indic|design|nomin|incaric|propong|scelg|individu|segnal)\w*\s+",
                          re.I)


def covering_span(message, quote):
    """The literal stretch of the USER message that holds, in order, every sentence of a
    quote stitched from whole sentences; None if any sentence is not in the message."""
    sentences = [x for x in re.split(r"(?<=[.;!?])\s+", (quote or "").strip()) if x]
    begin = position = None
    for sentence in sentences:
        found = message.find(sentence, position or 0)
        if found < 0:
            return None
        begin = found if begin is None else begin
        position = found + len(sentence)
    return message[begin:position] if len(sentences) > 1 else None


def _designating_part(value):
    """The sentences that name the designated persons: from the first one naming a person,
    up to a sentence that names nobody new (another designation, a remark, a confirmation)."""
    from app.compilation_person_cards import PERSON_NAME, person_name

    kept, named = [], set()
    for sentence in re.split(r"(?<=[.;!?])\s+", value):
        found = {person_name(m[0]) for i in _people_spans(sentence)
                 if (m := PERSON_NAME.match(sentence, i))} - {None}
        if kept and (not found or found <= named):
            break
        if found:
            kept.append(sentence)
            named |= found
    return " ".join(kept).strip() or value


def designation_values(value, lines):
    """Literal spans of the USER reply on the blank lines, persons kept whole and in order:
    {cid: text}. With more persons than lines the first lines take one more person each
    (balanced); without a recognizable person the whole reply goes on the first line."""
    value = _designating_part(value.strip())
    if not lines or not value:
        return {}
    starts = _people_spans(value) or [0]  # a lead-in («Indico», «designo») is not a name
    groups, rest = [], list(starts)
    for left in range(min(len(lines), len(starts)), 0, -1):
        take = -(-len(rest) // left)
        groups.append(rest[0])
        rest = rest[take:]
    bounds = [*groups, len(value)]
    result = {}
    for cid, begin, end in zip(lines, bounds, bounds[1:]):
        parts = re.split(r"(?<=[.;!?])\s+", value[begin:end].strip())
        while len(parts) > 1 and not _people_spans(parts[-1]):
            parts.pop()  # the next sentence's lead-in («Indico anche») stays out
        piece = re.sub(r"\s+(?:e|ed)$", "", " ".join(parts).strip(" ,;.")).strip(" ,;.")
        if piece:
            result[cid] = piece
    return result


_CONFIRM = re.compile(r"\b(?:confermo|confermiamo|selezion\w*|barr(?:a|o|are|arla|atela)|"
                      r"spunt\w*)\b", re.I)
_DECLARED = re.compile(r"\b(?:dichiarazion\w*|casell\w*|attestazion\w*|veridicit\w*)\b", re.I)
_REFUSED = re.compile(r"\b(?:non|nessun\w*|mai)\s+(?:\w+\s+){0,2}?(?:confermo|confermiamo|"
                      r"selezion\w*|barr\w*|spunt\w*)", re.I)


def box_assent(quote, message, *, alone):
    """The USER sentence that ticks a declaration box, or None (ADR-12).

    The reply itself may be a plain explicit assent to the closed question («sì», «confermo»);
    otherwise a sentence of the message must confirm or select a declaration, without a
    negation of that verb. The message is read only when this slot is the turn's only one
    with boxes (`alone`), so a confirmation is never shared between two declarations."""
    from app.compilation_procedural_consent import explicit_assent

    if explicit_assent(quote):
        return quote
    for sentence in re.split(r"(?<=[.;!?])\s+", quote + ("\n" + message if alone else "")):
        if (_CONFIRM.search(sentence) and _DECLARED.search(sentence)
                and not _REFUSED.search(sentence)):
            return sentence.strip()
    return None


def clause_conditions(data, proofs):
    """v6: open MODEL conditions anchored on the FORM clause of a decision. They state the
    decision's own clause («in case of …, the persons are:»), so the decision's answer
    settles them; they never hold its question. Empty on earlier profiles."""
    from app.compilation_profile import coverage

    if not coverage(data):
        return set()
    anchors = {p.get("paragraph_id") for p in proofs or []} - {None}
    answers = (data.get("dialogue") or {}).get("answers", {})
    return {key for key, item in (data.get("audit") or {}).get("conditions", {}).items()
            if (item.get("form_evidence") or {}).get("paragraph_id") in anchors
            and item.get("result") not in {"true", "false"}
            and "condition:" + key not in answers}


def imply_clause(data, slot, record):
    """The written decision confirms its own clause: a CONDITION_TRUE receipt implied by it
    (`implied_by`), for the fields that clause governs. Returns the conditions confirmed."""
    from app.compilation_scope_review import proof, target

    answers = data["dialogue"].setdefault("answers", {})
    fields = data["audit"]["fields"]
    implied = []
    for key in sorted(clause_conditions(data, slot.get("form_evidence"))):
        item = data["audit"]["conditions"][key]
        ids = [f["candidate_id"] for f in fields if key in f.get("conditions", [])
               and not any(answers.get("condition:" + c, {}).get("applies") is False
                           for c in f.get("conditions", []))]
        if not ids:
            continue
        receipt = {"action": "CONDITION_TRUE", "applies": True, "provenance": "USER",
                   "user_quote": record["user_quote"],
                   "label": item.get("reason") or item["form_evidence"]["quote"],
                   "form_clause": item["form_evidence"]["quote"],
                   "ambiguity_check": record.get("ambiguity_check"),
                   "implied_by": record["key"], "affected_fields": ids}
        receipt["scope_validation"] = proof(target(data, "condition:" + key, ids), receipt)
        answers["condition:" + key] = receipt
        implied.append(key)
    return implied


def reimply_clauses(data):
    """ADR-29 (v6.2): the clause receipts of the written decisions, implied again.

    The receipts implied by other receipts are withdrawn and implied again at each turn
    (imply_label_receipts); those implied by a decision were withdrawn but never implied again:
    the clause condition went back to open and the decision's values lost their checked scope
    (real runs: designations recorded and never written). A decision still written implies them
    again, as at the turn it was written; a withdrawn or superseded decision implies nothing.
    Returns the conditions confirmed."""
    from app.compilation_profile import receipt_followup

    if not receipt_followup(data):
        return []
    dialogue = data.get("dialogue") or {}
    answers, users = dialogue.get("answers", {}), dialogue.get("user_values", {})
    implied = []
    for key, record in list(answers.items()):
        written = record.get("written_fields") or {}
        if (key.startswith("decision:") and record.get("provenance") == "USER"
                and record.get("write_authorized") is True and record.get("form_evidence")
                and any(users.get(cid, {}).get("decision_key") == key for cid in written)):
            implied += imply_clause(data, {"form_evidence": record["form_evidence"]},
                                    {**record, "key": key})
    return implied


def write_decision(data, slot, record, layout, message, *, alone):
    """ADR-26 (v6): the USER answer to a designation or attestation is written.

    Text lines of a designation take literal spans of the reply (one or more persons per line).
    A declaration box of the clause is ticked only with an explicit USER assent (`box_assent`),
    never from names, SOURCE facts or a branch. Each value has its own receipt; the DOCX
    validator and the export gates check them like any USER value. Returns {cid: value}."""
    from app.compilation_profile import coverage
    from app.compilation_scope_review import scope_receipt
    from app.compilation_sessions import validate_value

    kind = slot.get("decision_type")
    if not coverage(data) or kind not in {"designation", "attestation"}:
        return {}
    candidates = data["catalog"]["candidates"]
    lines = [c for c in slot["field_ids"] if candidates.get(c, {}).get("type") == "text"]
    boxes = [c for c in slot["field_ids"] if candidates.get(c, {}).get("type") == "checkbox"]
    values = designation_values(record.get("value") or "", lines) if kind == "designation" \
        else {}
    assent = box_assent(record["user_quote"], message, alone=alone) if boxes else None
    if assent:
        values.update(dict.fromkeys(boxes, True))
    dialogue = data["dialogue"]
    if values:
        imply_clause(data, slot, record)  # before the field receipts, which see it
    written = {}
    for cid, value in values.items():
        field = decision_field(data, cid, slot)
        if field is None or type(value) is str and validate_value(
                layout, {**field, "id": cid}, value, user=True)["validation_codes"]:
            continue
        quote = record["user_quote"]
        reply = {"action": "VALUE", "user_quote": quote, "value": value}
        receipt = {"action": "VALUE", "user_quote": quote, "provenance": "USER",
                   "label": field["label"], "value": value, "origin": "decision",
                   "decision_key": record["key"],
                   "ambiguity_check": record.get("ambiguity_check"),
                   **({"assent_quote": assent} if value is True else {})}
        data["audit"]["fields"] = [field if f["candidate_id"] == cid else f
                                   for f in data["audit"]["fields"]]
        receipt.update(scope_receipt(data, "field:" + cid, [cid], reply))
        dialogue.setdefault("answers", {})["field:" + cid] = receipt
        dialogue.setdefault("user_values", {})[cid] = {
            "value": value, "user_quote": quote, "provenance": "USER", "label": field["label"],
            "origin": "decision", "decision_key": record["key"],
            **({"assent_quote": assent} if value is True else {})}
        written[cid] = value
    return written


def _evidence(data, cid, evidence):
    """A box quotes its own FORM line; a blank line quotes the clause that introduces it."""
    candidate = data["catalog"]["candidates"].get(cid, {})
    paragraphs = {p["id"]: p for b in data["catalog"].get("blocks", [])
                  for p in b.get("paragraphs", [])}
    own = paragraphs.get(candidate.get("context_id"), {})
    if candidate.get("type") == "checkbox" and re.search(r"[^\W_]", own.get("text", "")):
        return {"paragraph_id": own["id"], "quote": own["text"]}
    proof = (evidence if isinstance(evidence, list) else [evidence or {}])[0] or {}
    return {"paragraph_id": proof.get("paragraph_id"), "quote": proof.get("quote", "")}


def decision_field(data, cid, slot):
    field = next((f for f in data["audit"]["fields"] if f["candidate_id"] == cid), None)
    if not field or cid not in data["writable_ids"] or (
            field.get("validation_errors")
            and data["catalog"]["candidates"].get(cid, {}).get("type") != "checkbox"):
        return None
    return {**field, "label": field.get("label") or slot.get("label") or "Decisione",
            "kind": field.get("kind") or "data", "disposition": "missing",
            "form_evidence": field.get("form_evidence") or _evidence(
                data, cid, slot.get("form_evidence"))}


def restore_fields(data, audit):
    """After a revalidation, destinations holding a USER decision keep their FORM metadata."""
    users = (data.get("dialogue") or {}).get("user_values", {})
    answers = (data.get("dialogue") or {}).get("answers", {})
    kept = {cid: v for cid, v in users.items() if v.get("origin") == "decision"}
    if not kept:
        return audit
    fields = []
    for field in audit.get("fields", []):
        cid = field["candidate_id"]
        decision = answers.get(kept.get(cid, {}).get("decision_key") or "", {})
        if cid in kept and not field.get("form_evidence") and decision.get("form_evidence"):
            field = {**field, "label": field.get("label") or decision.get("label"),
                     "kind": field.get("kind") or "data", "disposition": "missing",
                     "form_evidence": _evidence(data, cid, decision["form_evidence"])}
        fields.append(field)
    return {**audit, "fields": fields}
