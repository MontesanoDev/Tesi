"""Conversation over the existing global session; no alternate writer or authorization.

Addressable FORM targets are distinct from the one question actually asked. Free
instructions are bound server-side, then checked by the ordinary independent guard.
"""

import re
from copy import deepcopy

MAX_TURN_PARTS = 4
MIN_BRANCH_UNLOCKS = 3
BARE_OPTION = re.compile(r"\W*(?:(?:l[ao]\s+)?(?:opzione|numero|n\.?)|l[ao])?\s*(\d{1,2})\W*", re.I)
SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-Ý«\"(\d])|\n+")
# A label naming a capacity is a branch of the FORM, never a mere label of the participant.
OPTION_QUOTE = re.compile(r"\bopzion[ei]\s*(?:n\.?\s*|numero\s*)?\d+\b", re.I)
TARGET_NUMBER = re.compile(
    r"\s*\(?\btargets?\s*(?:n\.?\s*)?(?:da\s*)?\d+(?:\s*(?:a|e|-)\s*\d+)*\)?", re.I)
CAPACITY_WORD = re.compile(r"\b(?:rappresentant\w*|professionist\w*|prestator\w*|societ\w*|studio|"
                           r"consorzi\w*|raggruppament\w*|mandatari\w*|mandant\w*|capogruppo|"
                           r"sottoscritt\w*|firmatari\w*|procurator\w*|associat\w*)\b", re.I)


ABBREVIATION = re.compile(
    r"(?:^|[\s(])(?:nn?|artt?|lett|co|cfr|lgs|dlgs|es|pag|sig|dott|ing|avv|geom|arch|prof|[^\W\d_])\.$",
    re.I)
PERSON_REQUEST = re.compile(
    r"\bdati(?:\s+anagrafici)?\s+(?:di|del|della)\s+"
    r"(?P<name>[^\W\d_]+(?:[’'\- ][^\W\d_]+){1,4}?)\s+"
    r"(?:nel|nella|sul|sulla|per\s+il|per\s+la|come)\s+"
    r"(?:(?:campo|sezione|parte)\s+(?:del\s+|della\s+)?)?[«\"]?(?:il\s+|la\s+)?"
    r"(?:sottoscritt\w*|firmatari\w*)", re.I)


def enabled(data):
    return data.get("conversation_revision") == 1


def fields(data):
    from app import compilation_place_date as place_date
    from app.compilation_source_reuse import signatory_fields
    from app.compilation_user_extraction import target_fields

    return {**{f["candidate_id"]: f for f in data.get("audit", {}).get("fields", [])},
            **signatory_fields(data), **target_fields(data), **place_date.target_fields(data)}


def targets(data):
    """All known FORM destinations, including answered/deferred ones; never fabricated IDs."""
    if not enabled(data) or data.get("phase") != "REVIEW":
        return []
    from app.compilation_global_dialogue import question_pool

    fresh = deepcopy(data)
    fresh["dialogue"].update(answers={}, latest_turn=None, requested_keys=[])
    pool = question_pool(fresh, all_targets=True)
    by_key = {q["key"]: q for q in pool}
    for cid, field in fields(data).items():
        if (cid not in data["writable_ids"] or not field.get("form_evidence")
                or field.get("validation_errors")
                or data["catalog"]["candidates"].get(cid, {}).get("type") != "text"
                or field.get("kind") in {"signature", "decorative", "choice", "declaration"}):
            continue
        by_key["field:" + cid] = {
            "key": "field:" + cid, "kind": "value", "field_ids": [cid],
            "label": field.get("label") or "Dato del modulo", "condition": "",
            "context": field["form_evidence"]["quote"], "impact": 1,
            "alternatives": [a["value"] for a in field.get("alternatives", [])]}
    # Choices are still guarded, condition-checked and cardinality-validated downstream.
    for key, group in data.get("audit", {}).get("choice_groups", {}).items():
        # The FORM capacity region exists only under an accepted condition. Its option is still
        # marked only by this explicit choice, and it can be given before it is the next question.
        capacity = (data.get("conversation_turn_revision") == 1
                    and group.get("origin") == "FORM_capacity_choice")
        if group.get("validation") != "GROUNDED_GROUP" or (
                group["selection"] == "unknown" and not capacity):
            continue
        by_key.setdefault("choice:" + key, {
            "key": "choice:" + key, "kind": "choice", "choice_group_id": key,
            "label": group["label"], "condition": "", "context": group["form_evidence"]["quote"],
            "field_ids": list(group["options"]), "impact": len(group["options"]),
            "alternatives": [o["label"] for o in group["options"].values()],
            "selection": group["selection"], "min_selected": group["min_selected"]})
    answers = data.get("dialogue", {}).get("answers", {})
    return [{**current_identity_scope(data, q), "target": n,
             "previous_action": answers.get(q["key"], {}).get("action")}
            for n, q in enumerate(by_key.values(), 1)]


def current_identity_scope(data, question):
    """Ask about the selected person's available data, not withdrawn facts.

    Later SOURCE derivations still require the ordinary scope extension. This
    affects the operation presented to USER/guard, never the MODEL condition.
    """
    from app.compilation_signatory_form import CONDITIONAL, SIGNER

    if (question["kind"] != "applicability" or question.get("authorization")
            or not SIGNER.search(question.get("condition", ""))
            or CONDITIONAL.search(question.get("condition", ""))):
        return question
    users = data.get("dialogue", {}).get("user_values", {})
    known = fields(data)

    def available(cid):
        field = known.get(cid, {})
        return users.get(cid) or (not field.get("validation_errors") and (
            field.get("validation") == "GROUNDED_PROPOSAL"
            or field.get("proposal_grounding") == "GROUNDED_PROPOSAL")
            and field.get("proposed_value", field.get("value")) is not None)

    for name, members in person_groups(data).items():
        if (name in question["field_ids"] and set(question["field_ids"]) <= members
                and users.get(name)):
            ids = [cid for cid in question["field_ids"] if available(cid)]
            return {**question, "field_ids": ids, "impact": len(ids),
                    "affected_fields": [known.get(cid, {}).get("label", "Dato personale")
                                        for cid in ids]}
    return question


def public_targets(data, entries):
    """Compact routing/explanation context. Lack of a proposal is never SOURCE absence."""
    from app.compilation_field_outcomes import field_outcomes

    outcomes = field_outcomes(data, set())["campi"]
    values = fields(data)
    users = data.get("dialogue", {}).get("user_values", {})
    groups = person_groups(data)
    from app.compilation_signatory_form import CONDITIONAL, SIGNER

    def identity_confirmations(q):
        members = groups.get(q["field_ids"][0], set()) if q["kind"] == "value" else set()
        return [c["target"] for c in entries if members and c["kind"] == "applicability"
                and not c.get("authorization") and q["field_ids"][0] in c["field_ids"]
                and set(c["field_ids"]) <= members
                and SIGNER.search(c.get("condition", ""))
                and not CONDITIONAL.search(c.get("condition", ""))]

    return [{**{k: q.get(k) for k in ("target", "kind", "label", "previous_action")},
             "context": q.get("context", "")[:240],
             "identity_confirmations": identity_confirmations(q),
             "alternatives": q.get("alternatives", []),
             "state": list(dict.fromkeys(outcomes.get(cid, {"esito": "non_valutato"})["esito"]
                       for cid in q["field_ids"])),
             "current_values": [users.get(cid, {}).get("value") or values.get(cid, {}).get(
                 "proposed_value", values.get(cid, {}).get("value")) for cid in q["field_ids"]][:3]}
            for q in entries]


def mixed_turns(compilation):
    """An answer to the active question may also carry instructions on other destinations."""
    return bool(compilation and (compilation.get("conversation_data") or {}).get(
        "conversation_turn_revision") == 1)


def without_repeated_edits(replies, edits):
    """One datum given twice by the router is one datum, on the destination it names.

    Real Minervino turns: «Sì, confermo…» and the signatory's name both on slot 1, the name also as
    an edit on its target. Two replies on one slot are both refused, so the confirmation was lost
    and asked again. Only an identical value and quote go; the rest meets the usual guard.
    """
    given = {(e.get("value"), e.get("user_quote")) for e in edits
             if isinstance(e, dict) and e.get("action") == "VALUE"}
    return [r for r in replies if not (
        isinstance(r, dict) and r.get("action") == "VALUE"
        and (r.get("value"), r.get("user_quote")) in given)]


def state_revision(compilation):
    return bool(compilation and (compilation.get("conversation_data") or {}).get(
        "dialogue_state_revision") == 1)


def literal_choice_values(replies, compilation, message=None):
    """A choice is its option numbers, which the guard checks against the user's sentence.

    The value of a choice reply is that sentence, as the router contract says. Real runs copied the
    FORM label there and a correct, verified choice was refused as not grounded. Any span of the
    quote already passed that check, so nothing about the choice itself is taken on trust here.

    A message that is only the number of the chosen option is itself the quote. Real manual turn:
    «4» after the numbered question; the model quoted the previous message, the guard agreed on the
    option and the literal check answered «not in the USER message». Another number stays refused.
    """
    from app.compilation_chat import contains_span

    if not mixed_turns(compilation):
        return replies
    kinds = {q.get("slot"): q.get("kind")
             for q in (compilation.get("question") or {}).get("slots", [])}
    bare = BARE_OPTION.fullmatch(message or "") if state_revision(compilation) else None
    result = []
    for r in replies:
        chosen = (isinstance(r, dict) and kinds.get(r.get("slot")) == "choice"
                  and r.get("action") == "VALUE" and r.get("selected_options") is not None)
        if chosen and bare and r["selected_options"] == [int(bare[1])]:
            r = {**r, "user_quote": message.strip(), "value": message.strip()}
        elif chosen and r.get("user_quote") and not (
                r.get("value") and contains_span(r["user_quote"], r["value"])):
            r = {**r, "value": r["user_quote"]}
        result.append(r)
    return result


def literal_quotes(replies, compilation, message):
    """(replies, the ones quoting what the message does not say).

    A value literally in the message is quoted with its sentence: real manual turn, «puoi mettere
    …» quoted as «metti …» and a verified name was refused. A quote with no such value goes back to
    the router: only the current message authorizes anything, never the history or the sources.
    """
    from app.compilation_chat import contains_span

    if not state_revision(compilation):
        return replies, []
    result, invented = [], []
    for r in replies:
        quote = r.get("user_quote") if isinstance(r, dict) else None
        if not quote or contains_span(message, quote):
            result.append(r)
            continue
        value = r.get("value")
        sentence = next((s for s in sentences(message) if value and contains_span(s, value)), None)
        if r.get("action") == "VALUE" and sentence:
            result.append({**r, "user_quote": sentence})
            continue
        result.append(r)
        invented.append(r)
    return result, invented


def only_choices_quote_an_option(replies, compilation):
    """A numbered option is a choice: not a text value, a branch confirmation or a deferral.

    Real dialogues: «scelgo l'opzione 4» became the text of a field named «in qualità di», or the
    confirmation of a condition quoting that heading. The sentence looked handled, so the choice
    was never recorded and was asked again. Left out here it stays to be read as a choice.
    """
    if not state_revision(compilation):
        return replies
    slots = {s.get("slot"): s for s in (compilation.get("question") or {}).get("slots", [])}
    return [r for r in replies if not (
        isinstance(r, dict) and OPTION_QUOTE.search(str(r.get("user_quote") or ""))
        and slots.get(r.get("slot"), {}).get("kind") != "choice")]


def without_target_numbers(answer):
    """The router's numbering of the destinations means nothing to the USER (real: «target 7»)."""
    return re.sub(r"\s+([,;:.)])", r"\1", TARGET_NUMBER.sub("", answer or ""))


def unseen_question(context):
    """The message of a second reading was written before this question existed.

    Real dialogue: «lascia vuote categorie, attestazioni e luogo/data» was read as the answer to the
    confirmation the first reading had just opened, and emptied the 52 data of the branch. What the
    USER did not see can be answered by no one: only instructions naming their destination remain.
    """
    return {**context, "question": None}


def sentences(message):
    result = []
    for piece in SENTENCE.split(message or ""):
        piece = (piece or "").strip()
        if piece and result and ABBREVIATION.search(result[-1]):
            result[-1] = f"{result[-1]} {piece}"  # «D. Lgs. n. 36/2023» is one sentence.
        elif piece:
            result.append(piece)
    return result


def signer_names(data):
    """The name destinations of whoever signs the FORM."""
    candidates = (data.get("catalog") or {}).get("candidates") or {}
    known, names = fields(data), list(person_groups(data))

    def signs(cid):
        before = (candidates.get(cid, {}).get("slot_context") or {}).get("before")
        return re.search(r"sottoscritt|firmatari",
                         f"{before} {known.get(cid, {}).get('label')}", re.I)

    return [cid for cid in names if signs(cid)] or names


def open_person_condition(data, name_id, available):
    """The confirmation still missing for the block of this person, the widest one."""
    block = person_groups(data).get(name_id, set())
    answers = (data.get("dialogue") or {}).get("answers", {})

    def missing(q):
        receipt = answers.get(q["key"], {})
        return receipt.get("applies") is not True or set(q["field_ids"]) - set(
            receipt.get("affected_fields") or [])

    return max((q for q in available if q["kind"] == "applicability"
                and not q.get("authorization") and len(set(q["field_ids"]) & block) >= 2
                and missing(q)), key=lambda q: len(set(q["field_ids"]) & block), default=None)


def route_person_request(plan, compilation, message):
    """«Metti tutti i dati di X nel sottoscritto»: destination and subject, read by the backend.

    Real dialogues, three FORMs, the same sentence: a question on which section, the number of a
    target, the name written again over itself, a confirmation on another condition. The plan
    gets the one operation the state allows; the ordinary guard and receipts still decide. Another
    person than the one recorded is no correction made here: it stays with the router.
    """
    if (not state_revision(compilation) or not isinstance(plan, dict)
            or plan.get("intent") not in {"explain", "edit_fields", "answer_fields"}):
        return plan
    match = PERSON_REQUEST.search(message or "")
    data = compilation.get("conversation_data") or {}
    if not match or not enabled(data):
        return plan
    from app.compilation_chat import contains_span
    from app.compilation_user_extraction import same_text, simple_name

    names = signer_names(data)
    if len(names) != 1 or not simple_name(match["name"]):
        return plan
    name_id = names[0]
    recorded = ((data.get("dialogue") or {}).get("user_values", {}).get(name_id) or {}).get("value")
    if recorded and not same_text(recorded, match["name"]):
        return plan
    available = targets(data)
    sentence = next((s for s in sentences(message) if contains_span(s, match[0])), match[0])
    target, edit = None, None
    if not recorded:
        target = next((q for q in available if q["key"] == "field:" + name_id), None)
        edit = target and {"target": target["target"], "action": "VALUE",
                           "value": match["name"], "user_quote": sentence}
    elif target := open_person_condition(data, name_id, available):
        edit = {"target": target["target"], "action": "CONDITION_TRUE", "user_quote": sentence}
    if not edit and not recorded:
        return plan  # Its destination is not available now: nothing to say on the router's behalf.

    def same_sentence(part):
        quote = str(part.get("user_quote") or "") if isinstance(part, dict) else ""
        return bool(quote) and (contains_span(match[0], quote) or contains_span(quote, match[0]))

    slots = {s.get("slot"): s for s in (compilation.get("question") or {}).get("slots", [])}
    replies = plan.get("replies") or []
    if target and any(same_sentence(r) and slots.get(r.get("slot"), {}).get("key") == target["key"]
                      and r.get("action") == edit["action"] for r in replies):
        return plan  # The router already answered the question that was open.
    replies = [r for r in replies if not same_sentence(r)]
    by_target = {q["target"]: q for q in available}
    edits = [e for e in plan.get("edits") or [] if isinstance(e, dict) and not (
        same_sentence(e) or by_target.get(e.get("target"), {}).get("key") == "field:" + name_id
        and same_text(e.get("value") or "", recorded or match["name"]))]
    if edit:
        edits.append(edit)
    if edits or replies:
        return ({**plan, "replies": replies, "edits": edits} if replies else {
            "intent": "edit_fields", "answer": "", "queries": [], "target": "form", "edits": edits})
    return {"intent": "explain", "target": "source", "queries": [], "answer": (
        f"Il sottoscritto è già {recorded} e per i suoi dati anagrafici non manca alcuna "
        "conferma: non ho modificato nulla.")}


def unrouted_sentences(message, quotes, *, stitched=False):
    """Sentences of the message no reply quoted: what a turn with many intents may have dropped."""
    from app.compilation_chat import contains_span

    # A quote stitched from several sentences (v6, router) is matched sentence by sentence.
    parts = [*quotes, *(p for q in quotes if q and stitched for p in sentences(q))]
    rest = []
    for sentence in sentences(message):
        if len(sentence.split()) < 3 and not re.search(r"\d", sentence):
            continue  # «Grazie.», «Ok.»: nothing to route.
        if not any(q and (contains_span(sentence, q) or contains_span(q, sentence))
                   for q in parts):
            rest.append(sentence)
    return rest


def _label_only(item, governed, candidates):
    """The condition's FORM quote is the text right before a slot it governs: no clause at all."""
    def clean(text):
        text = re.sub(r"\[\[[^\]]*\]\]|[._…]{2,}|[☐☑☒“”\"]", " ", str(text or ""))
        return " ".join(text.casefold().split()).strip(" ,;:.")

    quote = clean((item.get("form_evidence") or {}).get("quote"))
    if not quote or CAPACITY_WORD.search(quote):
        return False
    return any(before and (quote == before or (
        quote.startswith(before + " ") and len(quote) <= len(before) + 30))
        for before in (clean((candidates.get(c, {}).get("slot_context") or {}).get("before"))
                       for c in governed))


def _before_every_field(item, candidates):
    """The title of the FORM, above any field: it can state no requirement about one of them.

    Real run: «DOMANDA DI ISCRIZIONE ALL'ELENCO…», as condition of 18 header and signatory data.
    """
    match = re.fullmatch(r"paragraph:(\d+)", str((item.get("form_evidence") or {}).get(
        "paragraph_id")))
    first = [int(m[1]) for cid in candidates if (m := re.match(r"p(\d+)\.", cid))]
    return bool(match and first and int(match[1]) < min(first))


def _company_of(audit, field):
    fact = (audit.get("facts") or {}).get(
        (field.get("proposal") or {}).get("fact_id") or field.get("fact_id")
        or field.get("proposed_fact_id"), {})
    if fact.get("entity") == "company" and fact.get("subject"):
        return " ".join(str(fact["subject"]).casefold().split())
    return None


def _label_company(data, key, field_ids):
    """The one company of a condition that is only the FORM label of a field it governs, or None."""
    audit = data.get("audit") or {}
    item = audit.get("conditions", {}).get(key, {})
    candidates = (data.get("catalog") or {}).get("candidates") or {}
    if item.get("aspect") not in {"participation", "identity"} or not (
            _label_only(item, field_ids, candidates) or _before_every_field(item, candidates)):
        return None
    fields = {f["candidate_id"]: f for f in audit.get("fields", [])}
    found = {c for c in (_company_of(audit, fields.get(cid, {})) for cid in field_ids) if c}
    return found.pop() if len(found) == 1 else None


def hide_labels_under_open_branch(data, pool):
    """While the branch about the same company is open, its label is not a question of its own.

    Real manual run: «dell'operatore economico», the literal label of its own field, held the
    company's 11 header fields as if it were a clause. Its answer comes from the branch
    (imply_label_receipts). Without such a branch the label is still asked, on its own.
    """
    if data.get("dialogue_state_revision") != 1:
        return pool
    audit = data.get("audit") or {}
    fields = {f["candidate_id"]: f for f in audit.get("fields", [])}

    def plain(q):
        return (q.get("kind") == "applicability" and not q.get("authorization")
                and not q.get("extension") and not q.get("stale_receipt"))

    labels = {q["key"]: company for q in pool if plain(q) and len(q.get("condition_ids", [])) == 1
              and (company := _label_company(data, q["condition_ids"][0], q["field_ids"]))}
    branches = [{_company_of(audit, fields.get(cid, {})) for cid in q["field_ids"]}
                for q in pool if plain(q) and q["key"] not in labels]
    return [q for q in pool if q["key"] not in labels
            or not any(labels[q["key"]] in companies for companies in branches)]


def imply_label_receipts(data):
    """A label takes the accepted USER confirmation of the branch about the same company.

    Same verified reply, own proof recomputed by the backend, `implied_by` naming its origin. It
    follows the branch at every turn: gone as soon as the branch is withdrawn, while an explicit
    USER answer on the label is never touched. It frees no person's data: a person's SOURCE
    proposal stays out unless another condition still governs it or the USER named that person.
    Returns the labels newly covered, for the receipt shown to the USER.
    """
    if data.get("dialogue_state_revision") != 1:
        return []
    from app.compilation_global_dialogue import documented_proposal
    from app.compilation_scope_review import proof, target, valid_receipt
    from app.compilation_source_reuse import pending_signatory_conditions

    audit = data.get("audit") or {}
    conditions = audit.get("conditions", {})
    answers = (data.get("dialogue") or {}).setdefault("answers", {})
    earlier = {k for k, r in answers.items() if r.get("implied_by")}
    for key in earlier:
        del answers[key]
    fields = {f["candidate_id"]: f for f in audit.get("fields", [])}
    branches = []
    for key, item in conditions.items():
        receipt = answers.get("condition:" + key, {})
        covered = receipt.get("affected_fields") or []
        if (item.get("aspect") in {"participation", "representation", "legal_type"} and covered
                and receipt.get("applies") is True
                and valid_receipt(data, "condition:" + key, receipt, covered[0])):
            branches.append(("condition:" + key, receipt,
                             {_company_of(audit, fields.get(cid, {})) for cid in covered}))
    branches.sort(key=lambda branch: -len(branch[1]["affected_fields"]))
    postponed, shown = pending_signatory_conditions(data), []
    for key, item in conditions.items():
        slot = "condition:" + key
        if (slot in answers or key in postponed or item.get("result", "unknown") != "unknown"
                or item.get("validation_errors") or not item.get("form_evidence")):
            continue
        governed = [f for f in fields.values() if key in f.get("conditions", [])
                    and not any(answers.get("condition:" + c, {}).get("applies") is False
                                for c in f.get("conditions", []))]
        company = _label_company(data, key, [f["candidate_id"] for f in governed])
        branch = company and next((b for b in branches if company in b[2]), None)
        if not branch:
            continue
        ids = [f["candidate_id"] for f in governed
               if _company_of(audit, f) == company or not documented_proposal(f)
               or f.get("source_reuse") or len(f.get("conditions", [])) > 1]
        receipt = {**deepcopy(branch[1]), "implied_by": branch[0], "affected_fields": ids}
        receipt["scope_validation"] = proof(target(data, slot, ids), receipt)
        answers[slot] = receipt
        if slot not in earlier:
            shown.append(item["form_evidence"]["quote"])
    return shown


def fit_turn_parts(replies, edits):
    """Keep a whole turn within four parts: (edits kept, quotes of the edits left out).

    A long message must not lose everything: answers to active questions stay, then writes come
    before deferrals, whose fields stay empty anyway. What is left out is told to the USER.
    """
    room = max(MAX_TURN_PARTS - len(replies), 0)
    if len(edits) <= room:
        return edits, []
    ranked = sorted(edits, key=lambda e: isinstance(e, dict) and e.get("action") in {
        "SKIP", "REFUSE"})
    return ranked[:room], [str(e.get("user_quote"))[:200] for e in ranked[room:]
                           if isinstance(e, dict) and e.get("user_quote")]


def bind_edits(compilation, edits, first_slot=1):
    """Private temporary slots, never presented as questions the user actually saw.

    From first_slot on when the same message also answers the active questions, which keep their
    numbers: every slot goes through the same guard and the same receipts.
    """
    from app.compilation_scope_review import context
    from app.compilation_user_extraction import frames

    data = compilation.get("conversation_data") or {}
    if not enabled(data) or compilation.get("paused") or not edits:
        raise ValueError("Modifiche libere non disponibili: riprendi la sessione")
    available = {q["target"]: q for q in targets(data)}
    if (len({e.target for e in edits}) != len(edits)
            or any(e.target not in available for e in edits)):
        raise ValueError("Destinazione della modifica non univoca")
    slots = [{**available[e.target], "slot": n, "direct_instruction": True,
              "destinations_shown": False, "question": ""}
             for n, e in enumerate(edits, first_slot)]
    active = [] if first_slot == 1 else [
        q for q in (compilation.get("question") or {}).get("slots", [])
        if not set(q.get("field_ids", [])) & {c for s in slots for c in s["field_ids"]}]
    both = [*active, *slots]
    if len(slots) > MAX_TURN_PARTS:
        raise ValueError("Massimo quattro risposte e modifiche per turno")
    return {**compilation, "question": {"kind": "clarifications", "slots": both,
            "field_ids": [], "message": (compilation.get("question") or {}).get("message", "")},
            "form_scope": context(data, both), "user_value_frames": frames(data, both)}, slots


def complete_person_reply(compilation, replies, message):
    """Keep the complete literal personal sentence when the router shortened its quote.

    The existing extractor owns segmentation. Only a sentence containing the routed
    quote and exactly the same parsed name is eligible; every extra still needs its
    own guard proof. No concatenation across sentences or subjects.
    """
    from app.compilation_chat import contains_span
    from app.compilation_user_extraction import extract

    if not compilation.get("conversation_data") or not enabled(compilation["conversation_data"]):
        return replies
    frames = compilation.get("user_value_frames", {})
    slots = {q["slot"]: q for q in (compilation.get("question") or {}).get("slots", [])}
    expanded, covered = {}, set()
    for reply in replies:
        frame = frames.get(str(reply.slot))
        if not frame or reply.action != "VALUE":
            continue
        candidates = []
        for sentence in re.split(r"(?<=[.!?])\s+", message):
            parsed = extract(frame, sentence) if contains_span(sentence, reply.user_quote) else None
            name = (parsed or {}).get("values", {}).get(frame["name_id"], {}).get("value")
            if name == reply.value and len((parsed or {}).get("values", {})) > 1:
                candidates.append((sentence, parsed))
        if len(candidates) == 1:
            sentence, parsed = candidates[0]
            expanded[reply.slot] = reply.model_copy(update={"user_quote": sentence})
            # Drop only redundant equal proposals; conflicting edits remain visible to guards.
            for other in replies:
                ids = slots.get(other.slot, {}).get("field_ids", [])
                found = parsed["values"].get(ids[0], {}) if len(ids) == 1 else {}
                if (other.slot != reply.slot and other.action == "VALUE" and
                        found.get("value") == other.value
                        and contains_span(sentence, other.user_quote)):
                    covered.add(other.slot)
    return [expanded.get(r.slot, r) for r in replies if r.slot not in covered]


def branch_choice_unlocks(data, q):
    """Destinations an explicit choice settles: the proposals held on it, what its branch governs.

    Real campaign: 24 runs of 24 asked the FORM capacity choice before the selective questions, 0
    of 4 after, with up to 27 documented values suspended on a choice nobody asked for.
    """
    if data.get("checkbox_policy_revision") != 1 or q.get("kind") != "choice":
        return 0
    audit, dialogue = data.get("audit") or {}, data.get("dialogue") or {}
    records = dialogue.get("hold_records", {})
    settled = {cid for cid in dialogue.get("held_candidate_ids", [])
               if q["key"] in {records.get(cid, {}).get("blocker_key"),
                               (records.get(cid, {}).get("resolution") or {}).get("key")}}
    group = audit.get("choice_groups", {}).get(q.get("choice_group_id"), {})
    if group.get("origin") == "FORM_capacity_choice":
        branch = {c for keys in group.get("applicable", {}).values() for c in keys}
        settled |= {f["candidate_id"] for f in audit.get("fields", [])
                    if set(f.get("conditions", [])) & branch
                    and f.get("proposed_value", f.get("value")) is not None}
    return len(settled)


def useful_questions(data, pool):
    """The questions whose answer changes the document, never every empty destination."""
    requested = set(data.get("dialogue", {}).get("requested_keys", []))
    pending = set(data.get("dialogue", {}).get("extraction_pending", {}))
    return [q for q in pool if q["key"] in requested or q.get("retry") or
            q.get("documented") or q.get("documented_alternatives") or
            q.get("subject_uncertain") or
            q.get("form_owned") and q["kind"] == "value" or
            set(q.get("field_ids", [])) & pending or
            branch_choice_unlocks(data, q) >= MIN_BRANCH_UNLOCKS]


def selective_pool(data, pool):
    """One useful next question, no questionnaire over every empty destination."""
    requested = set(data.get("dialogue", {}).get("requested_keys", []))
    useful = useful_questions(data, pool)
    # What the answer unlocks comes first: a signatory name opens a whole personal block.
    members = person_groups(data) if data.get("conversation_turn_revision") == 1 else {}

    def unlocks(q):
        return (len(members.get(q["field_ids"][0], ())) if q.get("form_owned")
                and q["kind"] == "value" else branch_choice_unlocks(data, q))

    chosen = sorted(useful, key=lambda q: (
        q["key"] not in requested, not q.get("retry"),
        -max(q.get("documented", 0), unlocks(q)), not q.get("documented_alternatives"),
        -q.get("impact", 0)))[:1]
    if not chosen:
        # ADR-23: nothing more unlocks data, but open USER topics are asked before the export.
        chosen = coverage_questions(data, pool)
    return [current_identity_scope(data, q) for q in chosen]


def person_groups(data):
    from app.compilation_source_reuse import _signatory_groups
    from app.compilation_user_extraction import groups

    result = {}
    for group in [*groups(data), *_signatory_groups(data)]:
        result.setdefault(group["name_id"], set()).update(group["targets"])
    return result


def archive(dialogue, key, *, reason, message):
    answer = dialogue.setdefault("answers", {}).pop(key, None)
    cid = key.removeprefix("field:")
    user = (dialogue.setdefault("user_values", {}).pop(cid, None)
            if key.startswith("field:") else None)
    if answer or user:
        dialogue.setdefault("superseded", []).append({"key": key, "answer": answer,
            "user_value": user, "reason": reason, "message": message})


def receipt_depends_on_person(data, key, receipt, members, *, signer=False):
    """The condition's own scope, not the union of its downstream destinations.

    Grouped confirmations retain independent per-condition proofs. A company
    condition can govern a person's office without selecting that person. Unknown
    scope stays conservative; signer powers/consents never transfer to a new signer.
    """
    affected = set(receipt.get("affected_fields", []))
    if receipt.get("authorization"):
        return signer or bool(members & affected)
    if not key.startswith("condition:"):
        return bool(members & affected)
    condition = data.get("audit", {}).get("conditions", {}).get(key.removeprefix("condition:"), {})
    quote = condition.get("form_evidence", {}).get("quote", "")
    from app.compilation_signatory_form import SIGNER

    personal_clause = SIGNER.search(quote) or re.search(
        r"\b(?:legale\s+rappresentante|procurator[ei])\b", quote, re.I)
    if personal_clause and (signer or members & affected):
        return True
    if not members & affected:
        return False
    scope = condition.get("scope", [])
    if not scope or any(s.get("kind") != "candidate" for s in scope):
        return True
    return bool(members & {s.get("id") for s in scope})


def before_change(data, slot, reply, message):
    """Withdraw dependent receipts BEFORE storing a changed identity. Preserve all history."""
    if not enabled(data):
        return
    dialogue = data["dialogue"]
    if slot["kind"] == "value" and reply.action == "VALUE":
        cid = slot["field_ids"][0]
        value = reply.normalized_value or reply.value
        field = fields(data).get(cid, {})
        old = dialogue.get("user_values", {}).get(cid, {}).get("value") or field.get(
            "proposed_value", field.get("value"))
        if old != value and cid in person_groups(data):
            from app.compilation_source_reuse import _signatory_groups

            signer = cid in {g["name_id"] for g in _signatory_groups(data)}
            dependent = person_groups(data)[cid] - {cid}
            for other in dependent:
                archive(dialogue, "field:" + other, reason="identity_changed", message=message)
                dialogue.get("extraction_pending", {}).pop(other, None)
                dialogue.get("reviewed_candidate_fingerprints", {}).pop(other, None)
            for key, receipt in list(dialogue.get("answers", {}).items()) if old else []:
                if (key.startswith(("condition:", "choice:")) or receipt.get("authorization")) \
                        and receipt_depends_on_person(
                            data, key, receipt, dependent | {cid}, signer=signer):
                    archive(dialogue, key, reason="identity_changed", message=message)
                    condition = data["audit"].get("conditions", {}).get(
                        key.removeprefix("condition:"), {})
                    if (key.startswith("condition:") and cid in {
                            s.get("id") for s in condition.get("scope", [])}
                            and condition.get("aspect") == "identity"):
                        requested = dialogue.setdefault("requested_keys", [])
                        if key not in requested:
                            requested.append(key)
            dialogue.setdefault("identity_changes", []).append({"candidate_id": cid,
                "previous_value": old, "value": value, "message": message})
    archive(dialogue, slot["key"], reason="user_correction", message=message)


def record_action(data, slot, reply, message):
    if not enabled(data):
        return
    dialogue = data["dialogue"]
    requested = dialogue.setdefault("requested_keys", [])
    if slot["key"] in requested:
        requested.remove(slot["key"])
    excluded = dialogue.setdefault("excluded_fields", {})
    if reply.action in {"SKIP", "REFUSE", "REOPEN"}:
        for cid in slot["field_ids"]:
            excluded[cid] = {"key": slot["key"], "action": reply.action, "message": message}
        if reply.action == "REOPEN":
            requested.append(slot["key"])
    elif reply.action in {"VALUE", "CONDITION_TRUE", "CONDITION_FALSE"}:
        for cid in slot["field_ids"]:
            if excluded.get(cid, {}).get("key") == slot["key"]:
                excluded.pop(cid)


def blocked_fields(data):
    if not enabled(data):
        return set()
    dialogue = data.get("dialogue", {})
    blocked = set(dialogue.get("excluded_fields", {}))
    # Documented options alone cannot select a checkbox in this conversational flow.
    # The ordinary scope/cardinality validators still verify every USER choice.
    from app.compilation_profile import coverage

    for cid, candidate in data["catalog"]["candidates"].items():
        if candidate.get("type") != "checkbox":
            continue
        user = dialogue.get("user_values", {}).get(cid, {})
        decision = dialogue.get("answers", {}).get(user.get("decision_key") or "", {})
        if (coverage(data) and user.get("origin") == "decision" and user.get("assent_quote")
                and (decision.get("written_fields") or {}).get(cid) is True):
            continue  # ADR-26: ticked by an explicit USER assent to its own declaration
        receipt = dialogue.get("answers", {}).get("choice:" + str(user.get("choice_group_id")), {})
        if receipt.get("action") != "VALUE" or receipt.get("selected_options") is None:
            blocked.add(cid)
    return blocked


def reconcile_identity(data, audit):
    """The immutable original proposal cannot reintroduce another person's properties.

    Only structurally proven person groups participate; SOURCE reuse then runs its usual
    evidence checks. A withdrawn MODEL proposal stays available in the audit history.
    """
    if not enabled(data):
        return audit
    from app.compilation_role_records import _same_person
    from app.compilation_source_reuse import _selection

    audit = deepcopy(audit)
    values = {f["candidate_id"]: f for f in audit["fields"]}
    # SOURCE reuse can discover an omitted FORM destination (e.g. the office).
    # Withdrawing that person's fact must not erase the physical target already
    # checked in an independent company receipt. Retain only FORM metadata, not
    # values, evidence, authority, validation verdicts or newly stamped receipts.
    previous = {f["candidate_id"]: f for f in data.get("audit", {}).get("fields", [])}
    for cid, field in values.items():
        old = previous.get(cid, {})
        if (not field.get("form_evidence") and not field.get("validation_errors")
                and old.get("form_evidence") and not old.get("validation_errors")
                and (old.get("source_reuse") or old.get("retained_form_target"))):
            field.update({k: deepcopy(old[k]) for k in (
                "label", "kind", "form_evidence", "conditions") if k in old})
            field["retained_form_target"] = True
    for name_id, members in person_groups(data).items():
        selected = _selection({**data, "audit": audit}, name_id)
        if not selected:
            continue
        name = selected[0]
        for cid in members - {name_id}:
            field = values.get(cid)
            if not field or not (field.get("proposal_grounding") or
                                     field.get("validation") == "GROUNDED_PROPOSAL"):
                continue
            fact = audit.get("facts", {}).get(
                field.get("fact_id") or field.get("proposed_fact_id"), {})
            subject = (field.get("source_reuse") or {}).get("subject") or fact.get("subject")
            if subject and _same_person(subject, name):
                continue
            previous = deepcopy(field)
            field.update(validation="REVIEW_REQUIRED", proposal=None, proposal_grounding=None,
                         value=None, proposed_value=None, written_value=None, source_evidence=[],
                         disposition="review", superseded_identity_proposal=previous)
            field.pop("source_reuse", None)
    return audit


# ---------------------------------------------------------------------------------------------
# v6 (dialogue_coverage_revision): coverage of USER topics, branch = choice, per-entity receipts.
# ---------------------------------------------------------------------------------------------

def _form_position(data):
    order, position = {}, {}
    for block in (data.get("catalog") or {}).get("blocks", []):
        for paragraph in block.get("paragraphs", []):
            order.setdefault(paragraph["id"], len(order))
        for table in block.get("tables", []):
            for row in table.get("rows", []):
                for cell in row:
                    for pid in cell.get("paragraph_ids", []):
                        order.setdefault(pid, len(order))
    for cid, candidate in ((data.get("catalog") or {}).get("candidates") or {}).items():
        # A table cell may have no paragraph of its own: its anchors place it in the FORM.
        places = [order[p] for p in [candidate.get("context_id"),
                                     *candidate.get("anchor_paragraph_ids", [])] if p in order]
        position[cid] = min(places, default=len(order))
    return position


def user_topic(data, q):
    """The USER topic of a question still open, or None: place and date, a declaration to
    confirm, a designation, a choice (ADR-23). A value the SOURCE should give is not a topic."""
    from app import compilation_place_date as place_date

    if q.get("kind") == "decision":
        return ("decision", q.get("decision_type") or q["key"])
    if q.get("kind") == "choice":
        return ("choice", q["key"])
    if q.get("authorization"):
        return ("authorization", q["key"])
    if q.get("kind") == "value" and set(q.get("field_ids", [])) & set(
            place_date.target_fields(data)):
        return ("place_date",)
    return None


def coverage_questions(data, pool, limit=3):
    """ADR-23: before the export offer every open USER topic is asked, in FORM order; questions
    on the same topic go in one turn. A deferral or an answer closes the topic (question_pool
    no longer returns it); a question left unanswered comes back."""
    from app.compilation_profile import coverage

    if not coverage(data):
        return []
    position = _form_position(data)
    topics = sorted((q for q in pool if user_topic(data, q)), key=lambda q: min(
        [position.get(cid, 10**6) for cid in q.get("field_ids", [])] or [10**6]))
    if not topics:
        return []
    first = user_topic(data, topics[0])
    return [q for q in topics if user_topic(data, q) == first][:limit]


def _designated(data):
    """Signatory groups whose FORM-owned name has a guarded USER value, by name destination."""
    from app.compilation_source_reuse import _selection, _signatory_groups

    result = {}
    for group in _signatory_groups(data):
        selection = _selection(data, group["name_id"])
        if selection:
            result[group["name_id"]] = (group, selection[1])
    return result


def imply_all(data):
    """The implied receipts of the current answers, in the order of a turn.

    ADR-29 (v6.2): the same pass runs before the first question, after the receipts of the
    initial request, so a clause they already cover (data above the capacity options, the
    signatory's entity) is not asked. Returns what each step newly covered."""
    from app.compilation_user_decisions import reimply_clauses

    return {"implied_labels": imply_label_receipts(data),
            "implied_clauses": reimply_clauses(data),
            "implied_entities": imply_entity_receipts(data),
            "implied_choices": imply_branch_choices(data),
            "implied_option_data": imply_option_identity(data)}


def imply_entity_receipts(data):
    """ADR-24: one confirmation per entity of a clause, not one per field.

    A condition whose governed fields all belong, in the same FORM clause, to the person the USER
    designated (the signatory's data) or to the company of a branch the USER confirmed, follows
    those USER receipts: own proof recomputed by the backend, `implied_by` naming its origin,
    withdrawn with them at the next turn. Any other field keeps the question.
    Returns the FORM clauses newly covered.
    """
    from app.compilation_profile import coverage

    if not coverage(data) or data.get("dialogue_state_revision") != 1:
        return []
    from app.compilation_global_dialogue import documented_proposal
    from app.compilation_scope_review import proof, target, valid_receipt
    from app.compilation_source_reuse import pending_signatory_conditions

    audit = data.get("audit") or {}
    conditions = audit.get("conditions", {})
    answers = (data.get("dialogue") or {}).setdefault("answers", {})
    fields = {f["candidate_id"]: f for f in audit.get("fields", [])}
    designated = _designated(data)
    companies = set()
    for key, item in conditions.items():
        receipt = answers.get("condition:" + key, {})
        covered = receipt.get("affected_fields") or []
        if (item.get("aspect") in {"participation", "representation", "legal_type"} and covered
                and receipt.get("applies") is True and not receipt.get("implied_by")
                and valid_receipt(data, "condition:" + key, receipt, covered[0])):
            companies |= {c for c in (_company_of(audit, fields.get(cid, {})) for cid in covered)
                          if c}
    postponed, shown = pending_signatory_conditions(data), []
    for key, item in conditions.items():
        slot = "condition:" + key
        ids = [cid for cid, f in fields.items() if key in f.get("conditions", [])
               and not any(answers.get("condition:" + c, {}).get("applies") is False
                           for c in f.get("conditions", []))]
        partial = answers.get(slot, {})
        # The same clause confirmed for one of its fields only (the signatory's name answered
        # with its condition) extends to the rest of that entity, like a new receipt would.
        narrower = (partial.get("action") == "CONDITION_TRUE" and partial.get("applies") is True
                    and partial.get("provenance") == "USER" and not partial.get("implied_by")
                    and set(partial.get("affected_fields") or []) < set(ids))
        if ((slot in answers and not narrower) or key in postponed
                or item.get("result", "unknown") != "unknown"
                or item.get("validation_errors") or not item.get("form_evidence")):
            continue
        paragraph = item["form_evidence"].get("paragraph_id")
        owner = elsewhere = None
        for name_id, (group, receipt) in designated.items():
            clause = {p["id"] for p in group.get("proofs", [])}
            members = set(group["targets"]) | {name_id}
            if paragraph in clause and ids and all(
                    cid in members or _company_of(audit, fields.get(cid, {})) in companies
                    for cid in ids) and set(ids) & members:
                owner = ("field:" + name_id, receipt)
                break
            # The MODEL anchored the condition elsewhere, but every field it would write is the
            # designated person's, in that person's clause: the clause of the fields counts.
            # Fields with nothing to write stay outside the receipt.
            own = [cid for cid in ids if cid in members]
            if (paragraph not in clause and own and not narrower
                    and all(cid in members or not documented_proposal(fields.get(cid, {}))
                            for cid in ids)):
                owner, ids = ("field:" + name_id, receipt), own
                elsewhere = receipt.get("value")
                break
        if owner is None:
            continue
        receipt = {"action": "CONDITION_TRUE", "applies": True, "provenance": "USER",
                   "user_quote": owner[1].get("user_quote", ""),
                   "label": item.get("reason") or item["form_evidence"]["quote"],
                   "form_clause": item["form_evidence"]["quote"],
                   "ambiguity_check": owner[1].get("ambiguity_check"),
                   "implied_by": owner[0], "affected_fields": ids,
                   **({"extends": deepcopy(partial)} if narrower else {})}
        receipt["scope_validation"] = proof(target(data, slot, ids), receipt)
        answers[slot] = receipt
        shown.append(f"i dati di {elsewhere}" if elsewhere else item["form_evidence"]["quote"])
    # Implied receipts are withdrawn and implied again at each turn: announced only once.
    announced = data["dialogue"].setdefault("announced_implied_entities", [])
    shown = [text for text in dict.fromkeys(shown) if text not in announced]
    announced.extend(shown)
    return shown


def imply_branch_choices(data):
    """ADR-25: a confirmed branch that is exactly one option of a single-choice group is that
    choice, so the option is not asked again. Declarations of the branch still need their own
    explicit assent (ADR-12): only the option box is chosen. Recomputed at every turn.
    Returns the option labels newly chosen."""
    from app.compilation_profile import coverage

    if not coverage(data):
        return []
    from app.compilation_scope_review import scope_receipt

    audit = data.get("audit") or {}
    dialogue = data.setdefault("dialogue", {})
    answers = dialogue.setdefault("answers", {})
    users = dialogue.setdefault("user_values", {})
    earlier = {}
    for key in [k for k, r in answers.items() if k.startswith("choice:") and r.get("implied_by")]:
        earlier[key] = answers.pop(key).get("selected_options")
    for cid in [c for c, v in users.items() if v.get("implied_by") and v.get("choice_group_id")]:
        del users[cid]
    confirmed = {k.removeprefix("condition:") for k, r in answers.items()
                 if k.startswith("condition:") and r.get("applies") is True
                 and r.get("provenance") == "USER" and not r.get("implied_by")}
    fields = {f["candidate_id"]: f for f in audit.get("fields", [])}
    shown = []
    for gid, group in audit.get("choice_groups", {}).items():
        options = list(group.get("options", {}))
        if (group.get("validation") != "GROUNDED_GROUP" or "choice:" + gid in answers
                or not (group.get("origin") == "FORM_capacity_choice"
                        or group.get("selection") == "single")
                or any(users.get(cid, {}).get("choice_group_id") == gid for cid in options)):
            continue
        shared = set(group.get("conditions", []))
        own = {cid: set(group.get("applicable", {}).get(cid) or [
            c for c in fields.get(cid, {}).get("conditions", []) if c not in shared])
            for cid in options}
        matching = [cid for cid in options if own[cid] & confirmed]
        if len(matching) != 1:
            continue
        cid = matching[0]
        origin = "condition:" + sorted(own[cid] & confirmed)[0]
        source = answers[origin]
        index = options.index(cid) + 1
        record = {"action": "VALUE", "user_quote": source.get("user_quote", ""),
                  "provenance": "USER", "label": group.get("label", ""), "value": str(index),
                  "selected_options": [index], "implied_by": origin,
                  "ambiguity_check": source.get("ambiguity_check")}
        record.update(scope_receipt(data, "choice:" + gid, options, record))
        answers["choice:" + gid] = record
        users[cid] = {"value": True, "provenance": "USER", "label": group["options"][cid]["label"],
                      "user_quote": record["user_quote"], "choice_group_id": gid,
                      "implied_by": origin}
        announced = dialogue.setdefault("announced_implied_choices", {})
        if announced.get(gid) != [index] and earlier.get("choice:" + gid) != [index]:
            shown.append(group["options"][cid]["label"])  # said once, when first implied
        announced[gid] = [index]
    return shown


_DECLARATION = re.compile(r"\b(?:dichiar\w*|attest\w*|impegn\w*|consens\w*|acconsent\w*|"
                          r"autorizz\w*|accett\w*|allega\w*|certific\w*)\b", re.I)


def imply_option_identity(data):
    """ADR-25 (g): the USER choice of an option authorizes the identifying data attached to that
    option (its name, tax data, seat, the persons it names), never its declarations.

    A model condition anchored between the chosen option and the next option of its group, on a
    paragraph without boxes or declaring verbs, whose governed destinations are all text slots
    of that region, follows the choice receipt (`implied_by`). A declaration, a box or a datum
    outside the region keeps its own question (ADR-12).
    """
    from app.compilation_profile import coverage

    if not coverage(data):
        return []
    from app.compilation_scope_review import proof, target

    audit = data.get("audit") or {}
    catalog = data.get("catalog") or {}
    candidates = catalog.get("candidates") or {}
    paragraphs = [p for b in catalog.get("blocks", []) for p in b.get("paragraphs", [])]
    order = {p["id"]: i for i, p in enumerate(paragraphs)}
    answers = (data.get("dialogue") or {}).setdefault("answers", {})
    fields = {f["candidate_id"]: f for f in audit.get("fields", [])}
    shown = []
    for gid, group in audit.get("choice_groups", {}).items():
        receipt = answers.get("choice:" + gid, {})
        options = list(group.get("options", {}))
        chosen = receipt.get("selected_options") or []
        if (receipt.get("action") != "VALUE" or receipt.get("provenance") != "USER"
                or len(chosen) != 1 or not 1 <= chosen[0] <= len(options)):
            continue
        anchors = sorted(order.get(candidates.get(cid, {}).get("context_id"), -1)
                         for cid in options)
        start = order.get(candidates.get(options[chosen[0] - 1], {}).get("context_id"), -1)
        following = [i for i in anchors if i > start]
        end = following[0] if following else min(start + 25, len(paragraphs))
        if start < 0:
            continue
        region = {paragraphs[i]["id"] for i in range(start + 1, end)}
        for key, item in audit.get("conditions", {}).items():
            slot = "condition:" + key
            anchor = (item.get("form_evidence") or {}).get("paragraph_id")
            if (slot in answers or anchor not in region or item.get("validation_errors")
                    or item.get("result", "unknown") != "unknown"):
                continue
            paragraph = paragraphs[order[anchor]]
            if paragraph.get("controls") or _DECLARATION.search(paragraph.get("text", "")):
                continue
            ids = [cid for cid, f in fields.items() if key in f.get("conditions", [])
                   and not any(answers.get("condition:" + c, {}).get("applies") is False
                               for c in f.get("conditions", []))]
            if not ids or any(candidates.get(cid, {}).get("type") != "text"
                              or candidates.get(cid, {}).get("context_id") not in region
                              for cid in ids):
                continue
            implied = {"action": "CONDITION_TRUE", "applies": True, "provenance": "USER",
                       "user_quote": receipt.get("user_quote", ""),
                       "label": item.get("reason") or item["form_evidence"]["quote"],
                       "form_clause": item["form_evidence"]["quote"],
                       "ambiguity_check": receipt.get("ambiguity_check"),
                       "implied_by": "choice:" + gid, "affected_fields": ids}
            implied["scope_validation"] = proof(target(data, slot, ids), implied)
            answers[slot] = implied
            shown.append(item["form_evidence"]["quote"])
    return shown


def merge_decision_assent(compilation, replies):
    """v6: a designation answered with names and, in the same message, a confirmation of its
    box is one reply. The confirmation is read from the message by the box gate (ADR-12,
    compilation_user_decisions.box_assent); a second reply to the same slot would make the
    guard refuse both."""
    from app.compilation_profile import coverage

    if not compilation or not coverage(compilation.get("conversation_data") or {}):
        return replies
    slots = {s["slot"]: s for s in (compilation.get("question") or {}).get("slots", [])}

    def get(reply, key):
        return reply.get(key) if isinstance(reply, dict) else getattr(reply, key, None)

    return [r for r in replies if not (
        get(r, "action") == "CONDITION_TRUE"
        and slots.get(get(r, "slot"), {}).get("kind") == "decision"
        and slots[get(r, "slot")].get("decision_type") == "designation"
        and any(get(o, "slot") == get(r, "slot") and get(o, "action") == "VALUE"
                for o in replies))]
