"""v7: the boxes of the FORM as choices of the USER (ADR-30).

Alternatives of one group are one question with every printed option. Choosing an option settles
the conditions that say nothing but «this option» and lets the datum printed beside it follow its
source; a real declaration keeps its own authorization. Boxes of services or categories that no
question asked are offered as optional groups, read from the FORM layout alone.

Everything is derived again from the receipts at each turn. Without the session flag nothing here
runs.
"""

import re
from copy import deepcopy

from app.compilation_card_text import printed

OPTIONAL = "DIALOGUE_optional"
MAX_OPTIONS = 32
_VERBS = (r"dichiar(?:a|o|ano|iamo|are|ando)|attest(?:a|o|ano|iamo|are|ando)|"
          r"certific(?:a|o|ano|iamo|are|ando)|garanti(?:sce|sco|scono|re)|"
          r"allega(?:|no|re|ndo)|assum(?:e|o|ono|ere)")
_STATES = re.compile(rf"\b(?:{_VERBS})\b", re.I)
_CLAUSE = re.compile(r"^\W*(?:e\s+)?(?:di|che)\b", re.I)
_PREFERENCE = re.compile(r"\b(?:settor[ei]|tipologi[ae]|categori[ae]|preferenz[ae]|class[ei]|"
                         r"prestazion[ei]|attivit[aà]|serviz(?:i|io)|specializzazion[ei]|"
                         r"ambit[io]|competenz[ae])\b", re.I)


def _enabled(data):
    from app.compilation_cards import enabled

    return enabled(data)


def declares(text):
    """The FORM text makes the USER state, accept or undertake something."""
    from app.compilation_conversation import _DECLARATION
    from app.compilation_procedural_consent import COMMITMENT

    return bool(_DECLARATION.search(text or "") or COMMITMENT.search(text or ""))


def _commits(text):
    """The same for the name of a service: «certificazione energetica» states nothing."""
    from app.compilation_procedural_consent import COMMITMENT

    return bool(_STATES.search(text or "") or COMMITMENT.search(text or ""))


def _layout(data):
    paragraphs = [p for b in data["catalog"].get("blocks", []) for p in b.get("paragraphs", [])]
    return paragraphs, {p["id"]: i for i, p in enumerate(paragraphs)}


# ------------------------------------------------------------------------- alternatives

def alternatives(data):
    """The groups of which the USER chooses one option."""
    return {gid: g for gid, g in (data.get("audit") or {}).get("choice_groups", {}).items()
            if g.get("validation") == "GROUNDED_GROUP" and (
                g.get("selection") == "single" or g.get("origin") == "FORM_capacity_choice")}


def _heading(paragraph):
    text = paragraph["text"].strip()
    return not (paragraph.get("text_with_fields") or paragraph.get("controls")) and (
        paragraph.get("outline_level") is not None or bool(text) and text.isupper())


def regions(data, group):
    """{option: paragraphs that belong to it}: its printed line, first, and what follows it up to
    the next option. After the last one only its line, unless a heading closes the group."""
    candidates = data["catalog"]["candidates"]
    paragraphs, order = _layout(data)
    lines = [(order.get(candidates.get(cid, {}).get("context_id"), -1), cid)
             for cid in group.get("options", {})]
    starts = [start for start, _ in lines]
    result = {}
    for start, cid in lines:
        if start < 0 or starts.count(start) > 1:
            continue  # Two options on one line: the line belongs to neither.
        end = start + 1
        if "table_id" not in (candidates[cid].get("location") or {}):
            later = [s for s in starts if s > start]
            if later:
                end = min(later)
            elif group.get("origin") == "FORM_capacity_choice":
                end = next((i for i in range(start + 1, min(start + 64, len(paragraphs)))
                            if _heading(paragraphs[i])), start + 1)
        result[cid] = [paragraphs[i]["id"] for i in range(start, end)]
    return result


def chosen_option(data, gid):
    """The option the USER chose, None while open or left empty."""
    group = (data.get("audit") or {}).get("choice_groups", {}).get(gid, {})
    receipt = (data.get("dialogue") or {}).get("answers", {}).get("choice:" + gid, {})
    options, chosen = list(group.get("options", {})), receipt.get("selected_options") or []
    if (receipt.get("action") == "VALUE" and receipt.get("provenance") == "USER"
            and len(chosen) == 1 and 1 <= chosen[0] <= len(options)):
        return options[chosen[0] - 1]
    return None


def option_conditions(data, group, own=None):
    """{option: open conditions anchored on its printed line}: they ask nothing but «this one»."""
    own = regions(data, group) if own is None else own
    line = {pids[0]: cid for cid, pids in own.items()}
    result = {cid: [] for cid in group.get("options", {})}
    for key, item in (data.get("audit") or {}).get("conditions", {}).items():
        cid = line.get((item.get("form_evidence") or {}).get("paragraph_id"))
        if cid and item.get("result", "unknown") == "unknown" and not item.get(
                "validation_errors"):
            result[cid].append(key)
    return result


def asked_by_choice(data, gid):
    """Conditions that the single choice of this group settles: they never hold its question."""
    if not _enabled(data) or gid not in alternatives(data):
        return set()
    return {c for keys in option_conditions(data, alternatives(data)[gid]).values() for c in keys}


def lines_of_options(data):
    """{paragraph: (group, option)} for every line that belongs to one alternative."""
    return {pid: (gid, cid) for gid, group in alternatives(data).items()
            for cid, own in regions(data, group).items() for pid in own}


def covered(data, q, open_keys, lines):
    """A question that the choice of one option already asks, or has already answered."""
    if q["kind"] == "applicability":
        item = (data["audit"].get("conditions") or {}).get(q.get("condition_id"), {})
        paragraph = (q["authorization"]["form_evidence"] if q.get("authorization") else
                     item.get("form_evidence") or {}).get("paragraph_id")
    elif q["kind"] == "value":
        paragraph = data["catalog"]["candidates"].get(q["field_ids"][0], {}).get("context_id")
    else:
        return False
    gid, cid = lines.get(paragraph, (None, None))
    answers = (data.get("dialogue") or {}).get("answers", {})
    return gid is not None and ("choice:" + gid in open_keys or "choice:" + gid in answers) \
        and chosen_option(data, gid) != cid


def settle(data):
    """The choice of an option answers the conditions of its line, and excludes the other ones.

    The receipts name the choice (`condition_group`): they are not decisions of their own, they
    are made again at every turn and disappear with it. The proof of the choice then covers its
    own consequences; one that no longer verified is not proved again. No box is ticked here."""
    from app.compilation_conversation import _form_position
    from app.compilation_scope_review import proof, scope_receipt, target, valid_receipt

    answers = data["dialogue"].setdefault("answers", {})
    verified = {gid for gid in (alternatives(data) if _enabled(data) else ())
                if (picked := chosen_option(data, gid)) and valid_receipt(
                    data, "choice:" + gid, answers["choice:" + gid], picked)}
    for key in [k for k, a in answers.items()
                if str(a.get("condition_group") or "").startswith("choice:")]:
        del answers[key]
    if not _enabled(data):
        return
    audit, candidates = data["audit"], data["catalog"]["candidates"]
    conditions, position = audit.get("conditions", {}), _form_position(data)
    for gid, group in alternatives(data).items():
        picked = chosen_option(data, gid)
        if picked is None:
            continue
        receipt, own = answers["choice:" + gid], regions(data, group)
        ownership = {pid: cid for cid, pids in own.items() for pid in pids}
        line = option_conditions(data, group, own)
        for key, item in conditions.items():
            slot = "condition:" + key
            evidence = item.get("form_evidence") or {}
            option = ownership.get(evidence.get("paragraph_id"))
            if (option is None or slot in answers or item.get("result", "unknown") != "unknown"
                    or item.get("validation_errors")):
                continue
            governed = [f["candidate_id"] for f in audit["fields"]
                        if key in f.get("conditions", [])]
            texts = [c for c in governed if candidates.get(c, {}).get("type") == "text"]
            if key not in line[option] and (option == picked or any(
                    candidates[c].get("context_id") not in own[option] for c in governed)):
                continue  # Inside the chosen option: imply_option_identity, or its own question.
            ids = sorted(dict.fromkeys([*texts, *group["options"]]),
                         key=lambda c: position.get(c, 10**6))
            applies = option == picked
            settled = {"action": "CONDITION_TRUE" if applies else "CONDITION_FALSE",
                       "applies": applies, "provenance": "USER",
                       "user_quote": receipt.get("user_quote", ""),
                       "label": item.get("reason") or evidence["quote"],
                       "form_clause": evidence["quote"],
                       "question": receipt.get("question") or group.get("label", ""),
                       "ambiguity_check": receipt.get("ambiguity_check"),
                       "condition_group": "choice:" + gid, "affected_fields": ids}
            settled["scope_validation"] = proof(target(data, slot, ids), settled)
            answers[slot] = settled
        if gid in verified:
            receipt.update(scope_receipt(data, "choice:" + gid, list(group["options"]), receipt))


def said_line_by_line(data, gid=None):
    """Conditions anchored on the lines of the alternatives (of one group, or of every one)."""
    lines = {pid for pid, (owner, _) in lines_of_options(data).items() if gid in {None, owner}}
    return {"condition:" + key for key, item in data["audit"].get("conditions", {}).items()
            if (item.get("form_evidence") or {}).get("paragraph_id") in lines}


def before_choice(data, gid):
    """A new choice replaces what was said, one option at a time, about the lines of its group."""
    from app.compilation_conversation import archive

    for key in said_line_by_line(data, gid) & data["dialogue"].get("answers", {}).keys():
        archive(data["dialogue"], key, reason="user_correction",
                message="Nuova scelta dalla scheda")


def authorized_by_choice(data, region):
    """V14 asks an assent for a datum printed beside an option. The explicit choice of that very
    option is that assent, unless the text states or commits to something (ADR-30)."""
    if not _enabled(data) or len(region["own_controls"]) != 1:
        return False
    cid = region["own_controls"][0]
    dialogue = data.get("dialogue") or {}
    user = dialogue.get("user_values", {}).get(cid) or {}
    receipt = dialogue.get("answers", {}).get("choice:" + str(user.get("choice_group_id")), {})
    return (user.get("value") is True and user.get("provenance") == "USER"
            and receipt.get("action") == "VALUE" and receipt.get("provenance") == "USER"
            and not declares(region["marked_clause"]))


# ------------------------------------------------------------------------- groups of the FORM

def _box_line(paragraph):
    return paragraph["text"].strip(" ☐☑☒\t")


def _record(title, options, form, *, selection, subject="Richiedente", name):
    return {"label": title[:250], "subject": subject, "property": name, "form": form,
            "selection": selection, "min_selected": 0, "conditions": [], "options": {
                cid: {"label": _box_line(p)[:250],
                      "form": {"paragraph_id": p["id"], "quote": p["text_with_choices"]}}
                for cid, p in options}}


def _capacity_regions(data):
    from app.compilation_branch_evidence import _capacity_region

    found = {}
    for cid, candidate in data["catalog"]["candidates"].items():
        if candidate["type"] == "checkbox" and not any(cid in o for _, o in found.values()):
            if region := _capacity_region(data["catalog"], cid):
                found[region[0]["id"]] = region
    return found


def _optional_records(data):
    """Boxes of services or categories, one record for each printed heading.

    A run of single-box lines under an instruction that speaks of categories, services and the
    like. An indented line belongs to the box above it. Lines that state something are left out."""
    paragraphs, _ = _layout(data)
    candidates, writable = data["catalog"]["candidates"], set(data["writable_ids"])
    boxes = {}
    for cid, c in candidates.items():
        if c["type"] == "checkbox":
            boxes.setdefault(c["context_id"], []).append(cid)
    runs, instruction = [], None
    for paragraph in paragraphs:
        own = boxes.get(paragraph["id"], [])
        if not own:
            if paragraph["text"].strip():
                instruction = paragraph
                runs.append((instruction, []))
            continue
        usable = (len(own) == 1 and own[0] in writable and paragraph.get("text_with_choices")
                  and "table_id" not in candidates[own[0]]["location"]
                  and _box_line(paragraph) and not _CLAUSE.search(paragraph["text"])
                  and not _commits(paragraph["text"]))
        if not usable or not runs:
            runs.append((instruction, []))
        if usable and instruction is not None:
            runs[-1][1].append((own[0], paragraph))
    records = {}
    for heading, lines in runs:
        if not lines or not _PREFERENCE.search(heading["text"]) or _commits(heading["text"]):
            continue
        for title, options in _sections(heading, lines):
            for start in range(0, len(options), MAX_OPTIONS):
                part = options[start:start + MAX_OPTIONS]
                gid = "facoltativo_" + part[0][1]["id"].removeprefix("paragraph:")
                first = part[0][1]
                records[gid] = _record(title, part, {
                    "paragraph_id": first["id"], "quote": first["text"].strip()},
                    selection="multiple", name="voci facoltative")
    return records


def _sections(heading, lines):
    def indent(paragraph):
        text = re.sub(r"^\s*\[\[[^\]]*\]\]", "", paragraph["text_with_choices"])
        return len(text) - len(text.lstrip())

    base = min(indent(p) for _, p in lines)
    entries = []
    for cid, paragraph in lines:
        if entries and indent(paragraph) >= base + 3:
            entries[-1].append((cid, paragraph))
        else:
            entries.append([(cid, paragraph)])
    result, flat = [], None
    for entry in entries:
        if len(entry) > 1:
            result.append((_box_line(entry[0][1]), entry))
            flat = None
        elif flat is None:
            flat = [*entry]
            result.append((heading["text"].strip(), flat))
        else:
            flat.extend(entry)
    return result


def complete(data, audit):
    """The audit with the groups the FORM layout proves and the analysis left out.

    The analysis is not touched: a group it validated keeps its boxes. Added here are the options
    of an «in qualità di» region, all of them, and the optional groups. Same validator, same
    receipts, same export gates as any other group; only a USER choice can tick one of them."""
    if not _enabled(data) or audit.get("version") != 12:
        return audit
    from app.compilation_branch_evidence import _model_owners
    from app.compilation_cards import form_fact
    from app.compilation_choices import validate_groups
    from app.compilation_global import _form_bindings

    catalog, conditions = data["catalog"], audit.get("conditions", {})
    paragraphs, local = _form_bindings(catalog)
    groups = deepcopy(audit.get("choice_groups", {}))
    current = {**data, "audit": {**audit, "choice_groups": groups}}

    def used():
        return {cid for g in groups.values() if g.get("validation") == "GROUNDED_GROUP"
                for cid in g.get("options", {})}

    added, replaced = {}, dict(audit.get("replaced_choice_groups", {}))
    for heading_id, (heading, options) in form_fact(data, "capacity", _capacity_regions).items():
        gid = "form_capacity_" + heading_id.removeprefix("paragraph:")
        if gid not in groups:
            if used() & options.keys():
                owners = _model_owners(groups, options)
                if not owners:
                    continue
                for owner in owners:
                    replaced[owner] = groups.pop(owner)
                if used() & options.keys():
                    continue
            record = {"label": heading["text"], "subject": "Richiedente",
                      "property": "qualità di partecipazione", "selection": "unknown",
                      "form": {"paragraph_id": heading["id"], "quote": heading["text"]},
                      "min_selected": 0, "options": options, "conditions": []}
            group = validate_groups({gid: record}, catalog, paragraphs, local, conditions)[gid]
            if group["validation"] != "GROUNDED_GROUP":
                continue
            groups[gid] = {**group, "origin": "FORM_capacity_choice"}
        if groups[gid].get("origin") == "FORM_capacity_choice":
            groups[gid]["applicable"] = option_conditions(current, groups[gid])
            added[gid] = groups[gid]
    for gid, record in form_fact(data, "optional", _optional_records).items():
        if used() & record["options"].keys():
            continue
        group = validate_groups({gid: record}, catalog, paragraphs, local, conditions)[gid]
        if group["validation"] == "GROUNDED_GROUP":
            groups[gid] = added[gid] = {**group, "origin": OPTIONAL}
    if not added:
        return audit
    owner = {cid: gid for gid, g in added.items() for cid in g["options"]}
    fields = []
    for field in audit["fields"]:
        cid = field["candidate_id"]
        if gid := owner.get(cid):
            option = groups[gid]["options"][cid]
            field = {**field, "choice_group_id": gid, "kind": field.get("kind") or "choice",
                     "label": field.get("label") or option["label"],
                     "form_evidence": field.get("form_evidence") or option["form_evidence"]}
        fields.append(field)
    return {**audit, "choice_groups": groups, "fields": fields,
            **({"replaced_choice_groups": replaced} if replaced else {})}


def _optional(data, group):
    """Offered, never asked: several boxes, none of them required."""
    return group.get("selection") == "multiple" and (
        group.get("origin") == OPTIONAL or not group.get("min_selected")
        or bool(_PREFERENCE.search(f"{group.get('label')} "
                                   f"{(group.get('form_evidence') or {}).get('quote')}")))


def optional_questions(data):
    """The optional groups still without an answer, in FORM order."""
    from app.compilation_conversation import _form_position

    audit, answers = data.get("audit") or {}, (data.get("dialogue") or {}).get("answers", {})
    fields = {f["candidate_id"]: f for f in audit.get("fields", [])}
    found = []
    for gid, group in audit.get("choice_groups", {}).items():
        if (group.get("validation") != "GROUNDED_GROUP" or not _optional(data, group)
                or "choice:" + gid in answers
                or any(_commits(o["label"]) for o in group["options"].values())):
            continue
        needed = set(group.get("conditions", [])) | {
            c for cid in group["options"] for c in fields.get(cid, {}).get("conditions", [])}
        if any(audit["conditions"].get(c, {}).get("result", "unknown") != "true"
               and answers.get("condition:" + c, {}).get("applies") is not True for c in needed):
            continue
        found.append({"key": "choice:" + gid, "kind": "choice", "label": group["label"],
                      "condition": "", "context": group["form_evidence"]["quote"],
                      "choice_group_id": gid, "field_ids": list(group["options"]),
                      "alternatives": [o["label"] for o in group["options"].values()],
                      "selection": group["selection"], "min_selected": group["min_selected"],
                      "impact": len(group["options"]), "optional": True})
    position = _form_position(data)
    return sorted(found, key=lambda q: min(position.get(c, 10**6) for c in q["field_ids"]))


def is_optional(data, q):
    group = data["audit"].get("choice_groups", {}).get(q.get("choice_group_id"), {})
    return q["kind"] == "choice" and _optional(data, group)


def heading_of(data, cid):
    """The instruction printed above a box: the nearest line without boxes."""
    paragraphs, order = _layout(data)
    start = order.get(data["catalog"]["candidates"][cid]["context_id"], 0)
    return next((printed(p["text"]) for p in reversed(paragraphs[:start])
                 if p["text"].strip() and not p.get("controls")), "")


def under_first(group):
    """The options the FORM prints indented under the first one, itself a box."""
    options = list(group["options"])
    first = group["options"][options[0]]["label"] if options else None
    return options[1:] if group.get("origin") == OPTIONAL and group["label"] == first else []
