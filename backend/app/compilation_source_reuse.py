"""Bounded SOURCE reuse after a registered USER signatory selection.

No inference of a signatory from a company role. An exact, unique personal
record supplies properties; USER supplies only the selection. Every export
recomputes these proposals from current SOURCE and receipts. Unsupported FORM
layouts and ambiguous records remain unresolved. The model response is immutable.

ADR-21 (14 December 2026): the inline signatory grammar of one FORM, the request sentences
naming the signatory and the role lines of one SOURCE format were removed. The person is
selected only by a guarded USER reply to the FORM-owned name question, in the dialogue or
from the initial request (compilation_decision_registry).

ADR-22 (v6): the selected person's properties and role come from the generic person-card reader
(compilation_person_cards): any SOURCE layout, labels with or without qualifiers, the role valid
at the reference date.
"""

import re
from collections import Counter
from copy import deepcopy

from app.compilation_global import _allowed_sources, _citation_audit, _shared_facts
from app.compilation_global_contract import SourceSpan
from app.compilation_profile import coverage, generic
from app.compilation_role_records import _same_person, _text
from app.compilation_sessions import validate_value


def _signatory_groups(data):
    from app.compilation_cards import form_fact

    return form_fact(data, "signatories", _read_signatory_groups)


def _read_signatory_groups(data):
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


def _replaceable(field, audit, name, value, prop, data=None):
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
                 and _text(fact.get("value", "")) == _text("via " + value)
                 # v6: the office the USER named, a literal part of the person's offices.
                 or prop == "role" and coverage(data) and _text(value) in _text(
                     fact.get("value", ""))))


def _identity(sources, name):
    """ADR-22: the person's card from the generic reader (compilation_person_cards), in any
    SOURCE layout. A personal tax code is required; homonyms, two tax codes for one name or one
    tax code for two names leave the person unidentified. Each property keeps its own line."""
    from app.compilation_person_cards import person

    sources = [s for s in sources if s.get("category") != "general"]
    found = person(sources, name)
    if not found or "name" in found["conflicts"] or "cf" not in found["attributes"]:
        return None
    by_chunk = {s["chunk_id"]: s for s in sources}
    attributes = found["attributes"]
    values = {k: v["value"] for k, v in attributes.items()}
    quotes = {k: v["quote"] for k, v in attributes.items()}
    source_of = {v["quote"]: by_chunk[v["chunk_id"]] for v in attributes.values()}
    card = attributes["cf"]["card"]
    source_of.setdefault(card["header"], by_chunk[card["chunk_id"]])
    return {"source": by_chunk[card["chunk_id"]], "header": card["header"], "values": values,
            "quotes": quotes, "source_of": source_of, "person": found, "by_chunk": by_chunk}


def _signatory_role(data, profile, receipt):
    """«In qualità di»: the signatory's role valid at the reference date (ADR-22).

    Several valid roles: the one the USER named with the designation, otherwise the only
    representation role. Ceased, future or uncertain roles never count. The value is the literal
    SOURCE span of that role, without company, scenario or date qualifiers."""
    from app.compilation_person_cards import (
        REPRESENTATION,
        canonical_roles,
        reference_date,
        role_value,
        valid_roles,
    )

    valid = valid_roles(profile["person"], reference_date(data))
    wanted = canonical_roles(receipt.get("user_quote", ""))
    chosen = [r for r in valid if set(r["roles"]) & wanted] if wanted else [
        r for r in valid if set(r["roles"]) & REPRESENTATION]
    values = {_text(role_value(r, wanted)): r for r in chosen if role_value(r, wanted)}
    if len(values) != 1:
        return None
    role = next(iter(values.values()))
    source = profile["by_chunk"].get(role["chunk_id"])
    if source is None or role["quote"] not in source["content"]:
        return None
    profile["source_of"].setdefault(role["quote"], source)
    return role_value(role, wanted), role["quote"]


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
        elif prop == "role" and profile.get("role"):
            result[cid] = (*profile["role"], prop)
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
        if "role" in group["targets"].values():
            profile["role"] = _signatory_role(data, profile, receipt)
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
        source_of = profile["source_of"]
        properties = _labelled_properties(group, profile)
        properties[name_id] = (name, profile["header"], "name")
        identity_quotes = list(dict.fromkeys([profile["header"], *[
            profile["quotes"][k] for k in ("first", "last", "cf") if k in profile["quotes"]]]))
        for cid, (value, quote, prop) in properties.items():
            field = fields.get(cid)
            if (not field or cid in (data.get("dialogue") or {}).get("user_values", {})
                    or cid not in data["writable_ids"] or field.get("source_reuse")
                    or not _replaceable(field, audit, name, value, prop, data)):
                continue
            proof_source = source_of[quote]
            fact = {"subject": name, "entity": "person",
                    "aspect": "representation" if prop == "role" else "identity", "property": prop,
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
                "house": "Numero civico di residenza", "role": "Carica del firmatario"}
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
                        chunk_id=source_of[q]["chunk_id"], quote=q), source_of[q], q)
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
    role_holder_pass(data, audit, fields, source_map)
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


# v6 (ADR-27): a FORM label naming a sector role is linked to the person who holds that role at
# the reference date. The domain vocabulary (compilation_person_cards.ROLES) replaces the
# literal comparison of FORM and SOURCE role labels; a role ceased or not yet started vetoes.

def _form_roles(data, cid, reach=3):
    """Domain roles named by the destination's own paragraph or by the nearest preceding
    paragraph that names one (at most `reach` paragraphs back, never across a table)."""
    from app.compilation_person_cards import roles_in

    catalog = data["catalog"]
    body = []
    for block in catalog.get("blocks", []):
        if block.get("tables"):
            body.append(None)
        body.extend(block.get("paragraphs", []))
    index = {p["id"]: i for i, p in enumerate(body) if p is not None}
    start = index.get(catalog["candidates"].get(cid, {}).get("context_id"))
    if start is None:
        return set()
    for i in range(start, max(start - reach, -1), -1):
        if body[i] is None:
            return set()
        if roles := {key for key, *_ in roles_in(body[i].get("text", ""))}:
            return roles
    return set()


def _card_fact(fact, found, source_map):
    """The rejected person fact re-grounded on the person card: same subject, same value,
    the card's literal quote; None if the card has no such value or the quote fails."""
    from app.compilation_person_cards import same_value

    value = str(fact.get("value") or "")
    for key, item in found["attributes"].items():
        if not value or not same_value(key, item["value"], value) or item["value"] != value:
            continue
        source = next((s for s in source_map.values() if item["quote"] in s.get("content", "")
                       and s.get("chunk_id") == item.get("chunk_id")), None) or next(
            (s for s in source_map.values() if item["quote"] in s.get("content", "")), None)
        if source is None:
            continue
        record = {"subject": fact["subject"], "entity": "person",
                  "aspect": fact.get("aspect") or "identity",
                  "property": fact.get("property") or key, "value": value,
                  "evidence": [{"chunk_id": source["chunk_id"], "quote": item["quote"]}]}
        validated = _shared_facts({"f": record}, source_map, reject_empty=True)["f"]
        if validated["validation"] == "GROUNDED_PROPOSAL":
            return {**validated, "id": fact.get("id"), "card_recovery": {
                "original_validation_errors": list(fact.get("validation_errors", []))}}
    return None


def role_holder_pass(data, audit, fields, source_map):
    """Recover a person fact refused only for its role link, veto one whose role is not valid.

    Recovery: the fact is SOURCE-grounded, its only errors are the role binding's, and its
    subject is the single holder, at the reference date, of the roles the FORM names there.
    Veto: the FORM names roles and the subject holds none of them at that date, while the
    SOURCE records that role for the subject with dates or a cessation.
    """
    from app.compilation_person_cards import (
        ROLES,
        holders,
        person,
        reference_date,
        role_valid,
    )
    from app.compilation_profile import coverage

    if not coverage(data):
        return 0
    reference = reference_date(data)
    sources = list(source_map.values())
    changed = 0
    for cid, field in list(fields.items()):
        if field.get("source_reuse") or cid in (data.get("dialogue") or {}).get(
                "user_values", {}):
            continue
        proposal = field.get("proposal") if isinstance(field.get("proposal"), dict) else {}
        fact = audit.get("facts", {}).get(field.get("fact_id") or proposal.get("fact_id") or "")
        if not fact or fact.get("entity") != "person":
            continue
        wanted = _form_roles(data, cid)
        if not wanted:
            continue
        found = person(sources, fact.get("subject", ""))
        if found is None:
            continue
        if fact.get("validation") != "GROUNDED_PROPOSAL":
            # ADR-22: the subject's card holds the same value with a literal quote.
            fact = _card_fact(fact, found, source_map)
            if fact is None:
                continue
            field = {**field, "subject_binding": {"validation_errors": list(
                field.get("validation_errors", []))}}
        recorded = [r for r in found["roles"] if set(r["roles"]) & wanted]
        valid = [r for r in recorded if role_valid(r, reference)]
        grounded = (field.get("validation") == "GROUNDED_PROPOSAL"
                    or field.get("proposal_grounding") == "GROUNDED_PROPOSAL")
        if grounded and recorded and not valid:
            fields[cid] = {**field, "validation": "REJECTED", "value": None,
                           "proposed_value": None, "written_value": None,
                           "validation_errors": [*field.get("validation_errors", []),
                                                 "Ruolo non valido alla data di riferimento"],
                           "role_validity": {"result": "rejected",
                                             "reference_date": reference.isoformat(),
                                             "roles": deepcopy(recorded)}}
            fields[cid].pop("proposal_grounding", None)
            changed += 1
            continue
        binding_errors = set((field.get("subject_binding") or {}).get("validation_errors", []))
        if (grounded or not binding_errors or set(field.get("validation_errors", []))
                - binding_errors or not valid):
            continue
        names = {h["key"] for key in wanted if key in ROLES
                 for h, _ in holders(sources, ROLES[key][0], reference)}
        if names != {found["key"]}:
            continue
        role = valid[0]
        fields[cid] = {**field, "validation": "REVIEW_REQUIRED", "validation_errors": [],
                       "proposal_grounding": "GROUNDED_PROPOSAL",
                       "proposed_value": fact["value"], "value": None, "written_value": None,
                       "fact_id": fact.get("id") or proposal.get("fact_id"),
                       "source_evidence": deepcopy(fact.get("source_evidence", [])),
                       "role_holder": {"method": "form_role_holder", "subject": found["name"],
                                       "roles": sorted(wanted), "role_quote": role["quote"],
                                       "role_chunk_id": role["chunk_id"],
                                       "reference_date": reference.isoformat(),
                                       "original_validation_errors": sorted(binding_errors)},
                       "semantic_review_required": True}
        changed += 1
    return changed
