"""Bounded SOURCE reuse after a registered USER signatory selection.

No inference of a signatory from a company role. An exact, unique personal
record supplies properties; USER supplies only the selection. Every export
recomputes these proposals from current SOURCE and receipts. Unsupported FORM
layouts and ambiguous records remain unresolved. The model response is immutable.

ADR-21 (14 December 2026): the inline signatory grammar of one FORM, the request sentences
naming the signatory and the role lines of one SOURCE format were removed. The person is
selected only by a guarded USER reply to the FORM-owned name question, in the dialogue or
from the initial request (compilation_decision_registry).
"""

import re
from collections import Counter
from copy import deepcopy

from app.compilation_global import _allowed_sources, _citation_audit, _shared_facts
from app.compilation_global_contract import SourceSpan
from app.compilation_profile import generic
from app.compilation_role_records import _identity as record_identity
from app.compilation_role_records import _same_person, _subject_records, _text, _uncertain
from app.compilation_sessions import validate_value

_PROPERTIES = {
    "luogo di nascita": "birth", "data di nascita": "date",
    "comune di residenza": "residence", "indirizzo di residenza": "address",
    "codice fiscale personale": "cf",
    "codice fiscale": "cf", "nome": "first", "cognome": "last",
}

def _signatory_groups(data):
    from app.compilation_signatory_form import inline_signatory_names, signatory_groups

    groups = signatory_groups(data["catalog"])
    if data.get("backend_revision") == 13:
        names = {g["name_id"] for g in groups}
        groups.extend(g for g in inline_signatory_names(data["catalog"])
                      if g["name_id"] not in names)
    return groups


def _selection(data, candidate_id):
    """The guarded literal USER answer to this FORM-owned name question, never a role."""
    dialogue = data.get("dialogue") or {}
    users, answers = dialogue.get("user_values", {}), dialogue.get("answers", {})
    user, receipt = users.get(candidate_id, {}), answers.get("field:" + candidate_id, {})
    name = user.get("value")
    if (isinstance(name, str) and user.get("provenance") == "USER"
            and receipt.get("provenance") == "USER" and receipt.get("action") == "VALUE"
            and receipt.get("value") == name and receipt.get("user_quote") == user.get("user_quote")
            and _text(name) in _text(user.get("user_quote", ""))):
        return name, receipt
    return None


def _replaceable(field, audit, name, value, prop):
    """A new independent proposal may supersede a failed binding, not a conflict."""
    if field.get("validation") == "GROUNDED_PROPOSAL" or field.get("proposal_grounding"):
        return False
    proposal = field.get("proposal")
    if proposal is None:
        return True
    if (not isinstance(proposal, dict)
            or proposal.get("disposition") not in {"value", "conditional"}
            or field.get("alternatives") or proposal.get("alternative_fact_ids")):
        return False
    fact = audit.get("facts", {}).get(proposal.get("fact_id"), {})
    return (fact.get("validation") == "GROUNDED_PROPOSAL" and fact.get("entity") == "person"
            and _text(fact.get("subject", "")) == _text(name)
            and (_text(fact.get("value", "")) == _text(value) or prop == "address"
                 and _text(fact.get("value", "")) == _text("via " + value)))


def _profiles(sources, name):
    """Read explicit labelled profiles; overlapping chunks remain independent."""
    records = []
    for source in sources:
        if source.get("category") == "general":
            continue
        lines = source["content"].splitlines()
        for index, line in enumerate(lines):
            # ADR-21: a section titled with the person's name, with or without a dash-separated
            # qualifier; no heading word of one SOURCE format is required.
            heading = re.fullmatch(r"\s*#{1,6}\s+(.+?)(?:\s+[-–—]\s+[^\n]*)?\s*", line)
            if not heading or _text(heading[1]) != _text(name):
                continue
            values, quotes, conflict = {}, {}, False
            for item in lines[index + 1:]:
                if re.match(r"\s*#{1,6}\s+", item):
                    break
                prop = re.fullmatch(r"\s*-\s+([^:\n]+):\s*(.+?)\.?\s*", item)
                if not prop or (key := _PROPERTIES.get(_text(prop[1]))) is None:
                    if item.strip():
                        break  # New prose/person is outside the labelled profile.
                    continue
                value = prop[2].strip()
                if _uncertain(value) or key in values and _text(values[key]) != _text(value):
                    conflict = True
                values[key], quotes[key] = value, item
            records.append({"source": source, "header": line, "values": values,
                            "quotes": quotes, "conflict": conflict})
    return records


def _identity(sources, name):
    sources = list(sources)
    records = _profiles(sources, name)
    if not records or any(r["conflict"] for r in records):
        return None
    for key in _PROPERTIES.values():
        if len({_text(r["values"][key]) for r in records if key in r["values"]}) > 1:
            return None
    complete = [r for r in records if re.fullmatch(r"[A-Z0-9]{16}", r["values"].get("cf", ""))
                and _text(r["values"].get("first", "") + " " + r["values"].get("last", ""))
                == _text(name)]
    if not complete:
        return None
    cf = _text(complete[0]["values"]["cf"])
    for source in sources:
        if source.get("category") == "general":
            continue
        for record in _subject_records(source["content"], None):
            other_cf = record_identity(record).get("cf")
            same_name = _same_person(record["subject"], name)
            if (same_name and other_cf and other_cf != cf) or (not same_name and other_cf == cf):
                return None  # Includes homonyms in differently formatted records.
    # No property transfer between partial records or people joined by name.
    return max(complete, key=lambda r: len(r["values"]))


def source_reuse_requested(data):
    if (data.get("audit") or {}).get("version") != 12:
        return False
    return any(_selection(data, g["name_id"]) for g in _signatory_groups(data))


_PROPOSAL_KEYS = {"proposal", "fact_id", "proposed_fact_id", "evidence", "source_evidence",
                  "subject_binding", "validation_errors", "value", "proposed_value", "property",
                  "proposal_grounding", "conditions", "condition_checks", "disposition"}


def _question_field(field):
    """The name field as a FORM-owned question. A MODEL proposal blocked by validation stays
    blocked and is only recorded: never a value, never released, and its MODEL conditions do
    not gate the question (they stay on the derived destinations, confirmed after the choice).
    Without a proposal, or with a usable one, the previous treatment is unchanged."""
    if not field.get("proposal"):
        return None if field.get("validation_errors") else field
    if not field.get("validation_errors"):
        return None  # The narrator reviews the usable proposal.
    question = {k: v for k, v in field.items() if k not in _PROPOSAL_KEYS}
    question["blocked_model_proposal"] = {k: field.get(k) for k in (
        "validation_errors", "fact_id", "conditions")}
    return question


def pending_signatory_conditions(data):
    """Conditions of a signatory block while its FORM-owned name question is unanswered.

    The SOURCE derivation adds the block's destinations only after the name: asked before it,
    a condition's USER scope could not include them (manual test 2 of 29 October: the
    signatory condition was confirmed first and the derived personal data stayed empty).
    Every condition governing a destination of the block waits; a deferred name releases them.
    ADR-21: the blocks are those of the generic FORM detector, not one FORM's grammar.
    """
    answers = (data.get("dialogue") or {}).get("answers", {})
    fields = {f["candidate_id"]: f for f in (data.get("audit") or {}).get("fields", [])}
    question = signatory_fields(data)
    pending = set()
    for group in _signatory_groups(data) if question else []:
        name_id = group["name_id"]
        if name_id not in question or "field:" + name_id in answers:
            continue
        pending |= {c for cid in group["targets"] for c in fields.get(cid, {}).get(
            "conditions", [])}
    # Never split one FORM clause: a held condition whose clause another segment also declares
    # outside the hold is asked with it now (manual test 3: the USER confirmed the society
    # clause for one segment only; the held one was never asked and its proposals stayed empty).
    conditions = (data.get("audit") or {}).get("conditions", {})
    shared = {equivalent_clause(item) for c, item in conditions.items() if c not in pending}
    return {c for c in pending if equivalent_clause(conditions.get(c) or {}) not in shared - {None}}


def equivalent_clause(condition):
    """The FORM clause under which question_pool asks equivalent conditions once, or None."""
    if condition.get("operator") != "semantic":
        return None
    return (condition.get("form_evidence") or {}).get("paragraph_id")


def signatory_fields(data):
    """One FORM-owned name question even if the model omitted a clarification."""
    if (data.get("audit") or {}).get("version") != 12:
        return {}
    fields = {f["candidate_id"]: f for f in (data.get("audit") or {}).get("fields", [])}
    result = {}
    # Derivation must not change the FORM target already checked by the USER guard.
    # Supply missing metadata, but preserve validated labels/anchors and their receipt.
    for group in _signatory_groups(data):
        cid = group["name_id"]
        field = fields.get(cid)
        if (cid in result or not field or field.get("source_reuse")
                or (field := _question_field(field)) is None):
            continue
        result[cid] = {**field, "label": field.get("label") or "Nome del firmatario della domanda",
            "kind": "data", "disposition": "review",
            "form_evidence": field.get("form_evidence") or {
                "paragraph_id": group["proofs"][0]["id"],
                "quote": group["proofs"][0]["text"]}}
    return result


def _labelled_properties(group, profile):
    """Extract only literal components; do not manufacture combined SOURCE text."""
    values, quotes = profile["values"], profile["quotes"]
    props = group["targets"]
    result = {}
    for cid, prop in props.items():
        if prop in {"birth", "residence", "birth_province", "residence_province"}:
            base = prop.removesuffix("_province")
            if base not in values:
                continue
            place = re.fullmatch(r"([^()\n]+?)\s*\(([A-Z]{2})\)", values[base])
            if prop.endswith("_province"):
                if place:
                    result[cid] = (place[2], quotes[base], prop)
            else:
                result[cid] = (place[1] if place and base + "_province" in props.values()
                               else values[base], quotes[base], prop)
        elif prop in {"date", "cf"} and prop in values:
            result[cid] = (values[prop], quotes[prop], prop)
        elif prop in {"address", "house"} and "address" in values:
            address = values["address"]
            # A preprinted 'via' may consume that exact prefix only. A corso,
            # viale or unlabelled/ambiguous house number is never silently changed.
            street = re.fullmatch(r"via\s+(.+)", address, re.I)
            split = re.fullmatch(r"(.+?)\s+(\d+[A-Za-z]?(?:/[A-Za-z0-9]+)?)", street[1]) \
                if street else None
            if prop == "house" and split:
                result[cid] = (split[2], quotes["address"], prop)
            elif prop == "address":
                proof = next((p for p in group["proofs"] if ("[[" + cid + "]]") in
                              p.get("text_with_fields", "")), None)
                prefix = proof["text_with_fields"].split("[[" + cid + "]]")[0] if proof else ""
                if re.search(r"\bvia(?:/piazza)?\s*$", prefix, re.I):
                    if street and ("house" not in props.values() or split):
                        result[cid] = (split[1] if "house" in props.values() else street[1],
                                       quotes["address"], prop)
                elif "house" not in props.values():
                    result[cid] = (address, quotes["address"], prop)
    return result


def _reuse_labelled(data, audit, fields, layout, project_id, sources):
    from app.compilation_attribution import check_source_target

    newly_assigned = 0
    groups = _signatory_groups(data)
    for group in groups:
        name_id = group["name_id"]
        if not (selection := _selection(data, name_id)):
            continue
        name, receipt = selection
        profile = _identity(sources.values(), name)
        if profile is None:
            continue
        # SOURCE grounding proves a fact, not its attribution to the person
        # selected for these FORM targets. Keep the fact/proof, veto the link.
        for cid in group["targets"]:
            existing = fields.get(cid, {})
            if not (existing.get("validation") == "GROUNDED_PROPOSAL"
                    or existing.get("proposal_grounding") == "GROUNDED_PROPOSAL"):
                continue
            fact = audit.get("facts", {}).get(existing.get("fact_id") or existing.get(
                "proposed_fact_id") or (existing.get("proposal") or {}).get("fact_id"), {})
            if fact and (fact.get("entity") != "person" or not _same_person(
                fact.get("subject", ""), name)):
                rejected = {**existing, "validation": "REJECTED", "value": None,
                    "written_value": None, "proposed_value": None,
                    "validation_errors": [*existing.get("validation_errors", []),
                        "Il fatto SOURCE non riguarda il firmatario scelto dall'utente"],
                    "selected_subject_check": {"result": "rejected", "subject": name,
                        "selection_receipt": deepcopy(receipt),
                        "actual_subject": fact.get("subject"), "entity": fact.get("entity")},
                    "coverage": {"state": "REJECTED_PROPOSAL", "origin": "BACKEND",
                                 "reason": "Soggetto diverso dal firmatario selezionato"}}
                rejected.pop("proposal_grounding", None)
                fields[cid] = rejected
        source = profile["source"]
        properties = _labelled_properties(group, profile)
        properties[name_id] = (name, profile["header"], "name")
        identity_quotes = [profile["header"], *[profile["quotes"][k]
                                                for k in ("first", "last", "cf")]]
        for cid, (value, quote, prop) in properties.items():
            field = fields.get(cid)
            if (not field or cid in (data.get("dialogue") or {}).get("user_values", {})
                    or cid not in data["writable_ids"] or field.get("source_reuse")
                    or not _replaceable(field, audit, name, value, prop)):
                continue
            proof_source = source
            fact = {"subject": name, "entity": "person", "aspect": "identity", "property": prop,
                    "value": value,
                    "evidence": [{"chunk_id": proof_source["chunk_id"], "quote": quote}]}
            validated = _shared_facts({"f": fact}, sources, reject_empty=True)["f"]
            checked = validate_value(layout, {"id": cid, "label": prop, "entity": "person"},
                                     value, proof_source, quote)
            target = check_source_target(cid, data["catalog"], validated,
                                         clause_subjects=generic(data))
            if (validated["validation"] != "GROUNDED_PROPOSAL" or checked["validation_codes"]
                    or checked["written_value"] != value or target["validation_codes"]):
                continue
            conditions = sorted(set(field.get("conditions", [])) | set(fields[name_id].get(
                "conditions", [])))
            if data.get("backend_revision") == 13:
                from app.compilation_factual_recovery import blocked_conditions

                if blocked_conditions(data, audit, conditions):
                    continue
            if any(audit["conditions"].get(c, {}).get("validation_errors") for c in conditions):
                continue
            checks = {c: {"result": audit["conditions"].get(c, {}).get("result", "unknown")}
                      for c in conditions}
            proof = group["target_proofs"][cid][0]
            labels = {"name": "Nome del firmatario scelto", "birth": "Luogo di nascita",
                "birth_province": "Provincia di nascita", "date": "Data di nascita",
                "cf": "Codice fiscale personale", "residence": "Comune di residenza",
                "residence_province": "Provincia di residenza", "address": "Via di residenza",
                "house": "Numero civico di residenza"}
            fields[cid] = {**field, "label": labels[prop], "kind": "data", "entity": "person",
                "disposition": "conditional" if conditions else "value", "conditions": conditions,
                "condition_checks": checks, "validation": "REVIEW_REQUIRED",
                "validation_errors": [], "proposal_grounding": "GROUNDED_PROPOSAL",
                "proposed_value": value, "value": None, "written_value": None,
                "source_evidence": validated["source_evidence"],
                "form_evidence": {"paragraph_id": proof["id"], "quote": proof["text"]},
                "coverage": {"state": "PROPOSED", "origin": "BACKEND",
                             "reason": "Riuso SOURCE dopo scelta USER"},
                "source_reuse": {"method": "selected_person_labelled_properties",
                    "subject": name, "selection_candidate_id": name_id,
                    "selection_receipt": deepcopy(receipt), "property": prop, "fact": fact,
                    "original_validation_errors": list(field.get("validation_errors", [])),
                    "form_quote": "\n".join(p["text"] for p in group["proofs"]),
                    "target_proofs": deepcopy(group["proofs"]), "identity_quotes": identity_quotes,
                    "identity_evidence": [_citation_audit(SourceSpan(
                        chunk_id=source["chunk_id"], quote=q), source, q)
                        for q in identity_quotes]},
                "semantic_review_required": True}
            newly_assigned += field.get("proposal") is None
    return newly_assigned


def reuse_selected_person(data, layout, project_id, sources):
    """Return a fresh effective audit; no writes, LLM calls or resolved values."""
    source_map = _allowed_sources(project_id, sources)
    audit = deepcopy(data["audit"])
    if audit.get("version") != 12:
        return audit
    dialogue = data.get("dialogue") or {}
    users = dialogue.get("user_values", {})
    fields = {f["candidate_id"]: f for f in audit["fields"]}
    newly_assigned = 0
    for cid, field in signatory_fields(data).items():
        if cid in users:
            fields[cid] = field
    newly_assigned += _reuse_labelled(data, audit, fields, layout, project_id, source_map)
    audit["fields"] = list(fields.values())
    if data.get("backend_revision") == 13:
        from app.compilation_factual_recovery import recover

        audit = recover(data, audit, layout, project_id, source_map)
    safety = {}
    if data.get("attribution_safety_revision") == 1:
        from app.compilation_attribution_safety import apply_attribution_safety

        audit, safety = apply_attribution_safety(audit, source_map)
    from app import compilation_subject_check

    subject_checked = compilation_subject_check.enabled(data)
    if subject_checked:
        audit = compilation_subject_check.apply(data, audit, source_map)
    reused = [f for f in audit["fields"] if f.get("source_reuse")]
    if reused:
        audit["source_reuse_count"] = len(reused)
    if (reused or safety or subject_checked
            or any(f.get("selected_subject_check") for f in audit["fields"])):
        audit["counts"] = dict(Counter(f["validation"] for f in audit["fields"]))
        audit["unassigned_count"] = max(0, audit.get("unassigned_count", 0) - newly_assigned)
        if "coverage_summary" in audit:
            counts = Counter(f["coverage"]["state"] for f in audit["fields"])
            for key, state in {"proposed": "PROPOSED", "rejected": "REJECTED_PROPOSAL",
                               "explained_unfilled": "EXPLAINED_UNFILLED",
                               "explicitly_unassessed": "UNASSESSED", "unexplained": "UNEXPLAINED",
                               "rejected_explanations": "REJECTED_EXPLANATION"}.items():
                audit["coverage_summary"][key] = counts[state]
    from app.compilation_value_completeness import refresh_reused

    return refresh_reused(audit, layout, data["catalog"], source_map)
