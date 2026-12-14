"""v5-generico (14 December 2026): ADR-17, registry start and generic deferrals.

Every form, request and source here is invented for the test: no text of a benchmark form,
request or source format is used, as the generic rules must not depend on them.
"""

import json
from copy import deepcopy

import pytest
from docx import Document
from test_compilation_catalog import encoded, native_checkbox
from test_compilation_global_dialogue import conditional, reply
from test_compilation_global_sessions import api, provider  # noqa: F401

from app import compilation_branch_evidence as branches
from app import compilation_decision_registry as registry
from app import compilation_global_dialogue as dialogue
from app import compilation_global_sessions as adapter
from app import compilation_reply_guard as guard
from app import compilation_scope_review as scope
from app import compilation_sessions as sessions
from app.compilation_chat import ClarificationReply
from app.compilation_choices import materialize_choices
from app.compilation_global import build_global_input, validate_global_proposal
from app.compilation_global_sessions import initial_state
from app.db import connection
from app.docx_templates import inspect_docx

HEADING = "Modalità di adesione all'elenco"
OPTIONS = ["Adesione come ente individuale", "Adesione come capofila di una cordata"]
REQUEST = ("Iscrivete la Fondazione Albaro all'elenco dei fornitori: aderiamo come capofila "
           "di una cordata con altri due enti.")
QUOTE = "aderiamo come capofila di una cordata"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def form(heading=HEADING, options=OPTIONS, tail=("Ragione sociale: ________",)):
    doc = Document()
    doc.add_paragraph(heading)
    for label in options:
        p = doc.add_paragraph()
        native_checkbox(p, legacy=False, checked=False)
        p.add_run(" " + label)
    for text in tail:
        doc.add_paragraph(text)
    return inspect_docx(encoded(doc))


def paragraph(catalog, pid):
    return next(p for b in catalog["blocks"] for p in b["paragraphs"] if p["id"] == pid)


def session_data(*, generic=True, selection="single", condition=False, layout=None,
                 group_label=HEADING, options=OPTIONS):
    tail = ("Sezione riservata alle cordate", "Ragione sociale: ________")
    layout = layout or (form(tail=tail) if condition else form())
    catalog = build_global_input(layout, "alpha", [])["form"]
    group = {"label": group_label, "subject": "Richiedente", "property": "adesione",
             "selection": selection, "min_selected": 0, "conditions": [],
             "form": {"paragraph_id": "paragraph:0", "quote": group_label}, "options": {}}
    for index, label in enumerate(options):
        cid = f"p{index + 1}.cb0"
        group["options"][cid] = {"label": label, "form": {
            "paragraph_id": f"paragraph:{index + 1}",
            "quote": paragraph(catalog, f"paragraph:{index + 1}")["text_with_choices"]}}
    payload = {"version": 12, "facts": {}, "fields": {}, "bindings": {}, "coverage": [],
               "clarifications": {}, "choice_groups": {"g": group}, "conditions": {}}
    if condition:  # Its only destination has no FORM anchor: never asked in the dialogue.
        payload["conditions"]["cordata"] = {
            "form": {"paragraph_id": "paragraph:3", "quote": tail[0]},
            "aspect": "participation", "operator": "semantic", "fact_ids": [],
            "scope": [{"kind": "candidate", "id": "p4.s0"}], "reason": "Ramo della cordata"}
    audit = validate_global_proposal(json.dumps(payload), layout, "alpha", [])
    data = initial_state(layout)
    data.update(catalog=catalog, audit=audit, generation_revision=3, dialogue_revision=1,
                dialogue={"answers": {}, "user_values": {}},
                user_context=[{"kind": "recorded_request", "provenance": "USER",
                               "user_quote": REQUEST}])
    data["writable_ids"] = list(catalog["candidates"])
    if generic:
        data["generic_revision"] = 1
    else:
        data.pop("generic_revision", None)
    return data


# ADR-17: a single-choice group is asked even when it may stay empty.

def test_a_single_choice_group_without_minimum_is_asked_only_with_the_generic_revision():
    assert "choice:g" in [q["key"] for q in dialogue.question_pool(session_data())]
    assert "choice:g" not in [q["key"] for q in dialogue.question_pool(
        session_data(generic=False))]
    assert "choice:g" not in [q["key"] for q in dialogue.question_pool(
        session_data(selection="unknown"))]


# Registry: which slots the initial request may answer.

def test_the_registry_reads_the_request_even_with_an_empty_pool():
    data = session_data(condition=True)
    assert not [q for q in dialogue.question_pool(data) if q["kind"] == "applicability"]
    slots = registry.open_slots([], data)
    assert [q["key"] for q in slots] == ["choice:g", "condition:cordata"]
    assert [q["slot"] for q in slots] == [1, 2]
    assert slots[1]["field_ids"] == ["p4.s0"] and slots[0]["field_ids"] == ["p1.cb0", "p2.cb0"]
    assert registry.open_slots([], session_data(generic=False, condition=True)) == []


def test_the_registry_offers_no_multiple_or_answered_group_and_no_authorization():
    assert registry.open_slots([], session_data(selection="multiple")) == []
    data = session_data(condition=True)
    data["dialogue"]["answers"] = {"choice:g": {"action": "SKIP"},
                                   "condition:cordata": {"action": "UNKNOWN"}}
    assert registry.open_slots([], data) == []
    pool = [{"slot": 1, "kind": "applicability", "key": "authorization:x", "authorization": {},
             "label": "Autorizzazione", "condition": "☐ dichiaro", "field_ids": ["p4.s0"]}]
    assert "authorization:x" not in [q["key"] for q in registry.open_slots(pool, data)]


def test_a_registered_answer_names_one_option_only_for_a_choice():
    with pytest.raises(ValueError):
        registry.RegisteredAnswer(slot=1, action="VALUE", user_quote=QUOTE)
    with pytest.raises(ValueError):
        registry.RegisteredAnswer(slot=1, action="CONDITION_TRUE", selected_option=1,
                                  user_quote=QUOTE)


def fake_model(monkeypatch, *, option=2, verdict="SUPPORTED", quote=QUOTE, action="VALUE"):
    calls = []

    async def model(client, settings, body, timeout, **kwargs):
        sent = json.loads(body["messages"][1]["content"])
        calls.append(sent)
        if kwargs["response_schema"]["title"] == "RegisteredAnswers":
            slot = next(s["slot"] for s in sent["slots"] if s["kind"] == (
                "choice" if action == "VALUE" else "applicability"))
            answer = {"slot": slot, "action": action, "user_quote": quote}
            if action == "VALUE":
                answer["selected_option"] = option
            raw = {"answers": [answer]}
        else:
            raw = {"checks": [{"slot": p["slot"], "result": "SUPPORTED", "scope_result": verdict}
                              for p in sent["proposals"]]}
        return json.dumps(raw), "fake", {}

    monkeypatch.setattr(registry, "get_ai_settings", adapter.get_ai_settings)
    monkeypatch.setattr(guard, "get_ai_settings", adapter.get_ai_settings)
    monkeypatch.setattr(registry, "request_model_content", model)
    return calls


@pytest.mark.anyio
async def test_a_choice_stated_in_the_request_selects_the_matching_box(
        provider, monkeypatch, tmp_path):  # noqa: F811
    data = session_data()
    calls = fake_model(monkeypatch)
    receipts = await registry.register_initial_decisions(data, [], tmp_path)
    receipt = receipts["choice:g"]
    assert receipt["selected_options"] == [2] and receipt["origin"] == "initial_request"
    assert receipt["provenance"] == "USER" and receipt["user_quote"] == QUOTE
    assert receipt["scope_validation"] and "checked_conditions" in receipt
    assert {cid: v["value"] for cid, v in receipts.user_values.items()} == {
        "p1.cb0": False, "p2.cb0": True}
    assert all(v["origin"] == "initial_request" for v in receipts.user_values.values())
    # The guard saw the numbered options of the group, as in the dialogue.
    assert calls[1]["slots"][0]["alternatives"] == OPTIONS
    data["dialogue"] = {"answers": dict(receipts), "user_values": receipts.user_values}
    assert not {"p1.cb0", "p2.cb0"} & scope.blocked_user_fields(data)
    assert materialize_choices(data, [], ["p1.cb0", "p2.cb0"])[0] == {
        "p1.cb0": False, "p2.cb0": True}
    saved = json.loads((tmp_path / "initial-decisions" / "result.json").read_text())
    assert saved["user_values"]["p2.cb0"]["value"] is True


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["guard", "quote", "option"])
async def test_no_box_without_a_literal_and_guarded_choice(
        provider, monkeypatch, tmp_path, change):  # noqa: F811
    data = session_data()
    fake_model(monkeypatch, **{"guard": {"verdict": "AMBIGUOUS"},
                               "quote": {"quote": "come capofila di tre enti"},
                               "option": {"option": 3}}[change])
    receipts = await registry.register_initial_decisions(data, [], tmp_path)
    assert dict(receipts) == {} and receipts.user_values == {}


@pytest.mark.anyio
async def test_the_registry_confirms_a_condition_no_dialogue_question_would_ask(
        provider, monkeypatch, tmp_path):  # noqa: F811
    data = session_data(condition=True)
    data["audit"]["choice_groups"] = {}
    fake_model(monkeypatch, action="CONDITION_TRUE")
    receipts = await registry.register_initial_decisions(data, [], tmp_path)
    receipt = receipts["condition:cordata"]
    assert receipt["applies"] is True and receipt["affected_fields"] == ["p4.s0"]
    assert receipts.user_values == {}


# ADR-17 in reconcile_branches: a MODEL group of unknown cardinality does not hide the choice.

CAPACITY = ["Titolare di un ente individuale", "Capofila di una cordata", "Membro di una cordata"]


def capacity_data(*, generic=True):
    layout = form("IN QUALITÀ DI", CAPACITY, ("Ragione sociale: ________", "DICHIARA"))
    data = session_data(generic=generic, selection="unknown", layout=layout,
                        group_label="IN QUALITÀ DI", options=CAPACITY)
    payload_condition = {"form": {"paragraph_id": "paragraph:2", "quote": CAPACITY[1]},
                         "aspect": "participation", "operator": "semantic", "fact_ids": [],
                         "scope": [{"kind": "candidate", "id": c} for c in ["p2.cb0", "p4.s0"]],
                         "reason": "Qualità del richiedente"}
    payload = {"version": 12, "facts": {}, "fields": {}, "bindings": {}, "coverage": [],
               "clarifications": {}, "conditions": {"cordata": payload_condition},
               "choice_groups": {"g": {
                   "label": "IN QUALITÀ DI", "subject": "Richiedente", "property": "qualità",
                   "selection": "unknown", "min_selected": 0, "conditions": [],
                   "form": {"paragraph_id": "paragraph:0", "quote": "IN QUALITÀ DI"},
                   "options": {
                       f"p{i + 1}.cb0": {"label": label, "form": {
                           "paragraph_id": f"paragraph:{i + 1}",
                           "quote": paragraph(data["catalog"], f"paragraph:{i + 1}")[
                               "text_with_choices"]}} for i, label in enumerate(CAPACITY)}}}}
    data["audit"] = validate_global_proposal(json.dumps(payload), layout, "alpha", [])
    data["dialogue"]["answers"]["condition:cordata"] = {
        "provenance": "USER", "action": "CONDITION_TRUE", "applies": True,
        "ambiguity_check": "SEMANTIC_GUARD", "question": "Condizione del modulo: cordata",
        "user_quote": QUOTE, "affected_fields": ["p4.s0"]}
    return data, layout


def test_a_model_group_of_unknown_cardinality_gives_way_to_the_explicit_choice():
    data, layout = capacity_data()
    assert data["audit"]["choice_groups"]["g"]["validation"] == "GROUNDED_GROUP"
    result = branches.reconcile_branches(data, layout, "alpha", [])
    assert list(result["choice_groups"]) == ["form_capacity_0"]
    assert result["replaced_choice_groups"]["g"]["selection"] == "unknown"
    assert result["choice_groups"]["form_capacity_0"]["applicable"] == {"p2.cb0": ["cordata"]}
    pool = dialogue.question_pool({**data, "audit": result})
    assert "choice:form_capacity_0" in [q["key"] for q in pool]
    old, layout = capacity_data(generic=False)
    assert list(branches.reconcile_branches(old, layout, "alpha", [])["choice_groups"]) == ["g"]


def test_a_single_choice_model_group_keeps_its_region():
    data, layout = capacity_data()
    data["audit"]["choice_groups"]["g"]["selection"] = "single"
    assert list(branches.reconcile_branches(data, layout, "alpha", [])["choice_groups"]) == ["g"]


# Bug 3: a generic deferral neither replaces nor archives an explicit decision.

def slot(kind="applicability", key="condition:c", **extra):
    return {"kind": kind, "key": key, **extra}


@pytest.mark.parametrize("previous,action,kept", [
    ("CONDITION_TRUE", "SKIP", True), ("CONDITION_FALSE", "UNKNOWN", True),
    ("CONDITION_TRUE", "REFUSE", False), ("SKIP", "UNKNOWN", False),
])
def test_only_a_deferral_meeting_an_explicit_decision_is_ignored(previous, action, kept):
    answers = {"condition:c": {"action": previous, "provenance": "USER"}}
    reply_ = ClarificationReply(slot=1, action=action, user_quote="per ora rimando")
    assert dialogue.kept_decision({"generic_revision": 1}, slot(), reply_, answers) is kept
    assert dialogue.kept_decision({}, slot(), reply_, answers) is False


def test_a_deferral_keeps_a_registered_choice_and_a_grouped_condition():
    reply_ = ClarificationReply(slot=1, action="SKIP", user_quote="non so, rimanda")
    flags = {"generic_revision": 1}
    choice = {"choice:g": {"action": "VALUE", "provenance": "USER"}}
    assert dialogue.kept_decision(flags, slot("choice", "choice:g"), reply_, choice)
    grouped = {"condition:b": {"action": "CONDITION_TRUE", "provenance": "USER"}}
    assert dialogue.kept_decision(flags, slot(condition_ids=["a", "b"], key="condition:a"),
                                  reply_, grouped)
    value = {"field:x": {"action": "VALUE", "provenance": "USER"}}
    assert not dialogue.kept_decision(flags, slot("value", "field:x"), reply_, value)


def stored(session):
    return sessions.get_session("alpha", session["id"])


def changed(session, change):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row, state = adapter._row_state(db, "alpha", session["id"], session["version"])
        change(state["global_compilation"])
        return sessions.save_state(db, row, state, "test_change")


@pytest.mark.anyio
async def test_a_generic_deferral_in_the_dialogue_keeps_the_confirmation(
        api, provider, monkeypatch):  # noqa: F811
    s = await conditional(api, monkeypatch)
    s = changed(s, lambda d: d.update(generic_revision=1))
    with connection() as db:
        _, state = adapter._row_state(db, "alpha", s["id"], s["version"])
    question = deepcopy(state["global_compilation"]["dialogue"]["question"])
    s, errors = reply(s, "CONDITION_TRUE", "Sì, la sezione riguarda il nostro ente")
    assert not errors

    def ask_again(d):
        d["dialogue"].update(phase="READY", question=deepcopy(question))

    s = changed(s, ask_again)
    s, errors = reply(s, "SKIP", "Per il resto non so, rimando ogni altra scelta")
    current = s["global_compilation"]["dialogue"]
    assert not errors and current["answers"]["condition:c"]["action"] == "CONDITION_TRUE"
    assert not current.get("superseded")
    assert current["latest_turn"]["kept_decisions"]
    s = changed(s, ask_again)
    s, errors = reply(s, "REFUSE", "No, non vale per noi: lascia vuoto")
    assert s["global_compilation"]["dialogue"]["answers"]["condition:c"]["action"] == "REFUSE"


# ADR-18: place and date are recognized from their own label and asked as values.

def dated_form():
    doc = Document()
    for text in ["Luogo e data ____________", "Luogo ________ Data ________",
                 "____________, lì ____________", "Il legale rappresentante ____________",
                 "Data di nascita ____________", "Luogo ____________", "Nato a ______ il ______"]:
        doc.add_paragraph(text)
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Data della sottoscrizione"
    table.cell(1, 0).text = "Firma"
    layout = inspect_docx(encoded(doc))
    catalog = build_global_input(layout, "alpha", [])["form"]
    payload = {"version": 12, "facts": {}, "fields": {}, "bindings": {}, "coverage": [],
               "clarifications": {}, "choice_groups": {}, "conditions": {}}
    data = initial_state(layout)
    data.update(catalog=catalog, generation_revision=3, dialogue_revision=1, generic_revision=1,
                audit=validate_global_proposal(json.dumps(payload), layout, "alpha", []),
                dialogue={"answers": {}, "user_values": {}})
    data["writable_ids"] = list(catalog["candidates"])
    return data


def test_place_and_date_slots_are_recognized_only_from_their_own_label():
    from app import compilation_place_date as place_date

    found = {cid: kind for cid, (kind, _) in place_date.destinations(
        dated_form()["catalog"]).items()}
    assert found == {"p0.s0": "place_date", "p1.s0": "place", "p1.s1": "date",
                     "p2.s0": "place", "p2.s1": "date", "t0.r0.c1": "date"}


def test_place_and_date_are_value_questions_only_with_the_generic_revision():
    data = dated_form()
    pool = {q["key"]: q for q in dialogue.question_pool(data)}
    assert pool["field:p0.s0"]["kind"] == "value"
    assert pool["field:p0.s0"]["label"] == "Luogo e data"
    assert pool["field:t0.r0.c1"]["label"] == "Data"
    assert "field:p3.s0" not in pool and "field:p4.s0" not in pool
    assert "p0.s0" in scope.derived_targets(data)
    data.pop("generic_revision")
    old = dialogue.question_pool(data)
    assert not [q for q in old if q["key"] == "field:p0.s0"]
    assert [q["decision_type"] for q in old if q["kind"] == "decision"] == ["location_date"]


def test_a_user_place_and_date_keeps_its_form_target_after_revalidation():
    from app import compilation_place_date as place_date

    data = dated_form()
    data["dialogue"]["user_values"]["p0.s0"] = {"value": "Genova, 3 marzo 2027",
                                                "provenance": "USER", "label": "Luogo e data"}
    restored = place_date.restore_fields(data, data["audit"])
    field = next(f for f in restored["fields"] if f["candidate_id"] == "p0.s0")
    assert field["form_evidence"]["quote"] == "Luogo e data ____________"
    untouched = next(f for f in restored["fields"] if f["candidate_id"] == "p1.s1")
    assert not untouched.get("form_evidence")


@pytest.mark.anyio
async def test_the_user_place_and_date_is_written_in_the_draft(
        api, provider, monkeypatch):  # noqa: F811
    from test_compilation_global_sessions import BASE, resolve

    doc = Document()
    doc.add_paragraph("Domanda di iscrizione all'elenco dei fornitori")
    doc.add_paragraph("Luogo e data ____________________")
    doc.add_paragraph("Firma ____________________")
    uploaded = await api.post("/api/projects/alpha/forms", files={
        "file": ("domanda.docx", encoded(doc))})
    assert uploaded.status_code == 201

    async def empty(*args, **kwargs):
        return json.dumps({"version": 12, "facts": {}, "fields": {}, "conditions": {},
                           "bindings": {}, "choice_groups": {}, "clarifications": {},
                           "coverage": []}), "simulated", {}

    monkeypatch.setattr(adapter, "request_model_content", empty)
    started = (await api.post(BASE, json={"form_id": uploaded.json()["id"], "engine": "global",
                                        "start_in_chat": True})).json()
    current = await resolve(api, changed(started, lambda d: d.update(generic_revision=1)))
    slot = next(s for s in current["chat"]["question"]["slots"] if s["key"] == "field:p1.s0")
    assert slot["kind"] == "value"
    message = "Genova, 3 marzo 2027"
    answer = ClarificationReply(slot=slot["slot"], action="VALUE", value=message,
                                user_quote=message)
    current, errors = dialogue.apply_replies("alpha", current["id"], current["version"],
                                             [answer], message)
    assert not errors
    current = await resolve(api, current)
    ids, conditions, users = dialogue.export_selection(current)
    assert users == ["p1.s0"]
    generated = await api.post(f"{BASE}/{current['id']}/global-draft", json={
        "version": current["version"], "candidate_ids": ids, "user_candidate_ids": users,
        "confirmed_condition_ids": conditions, "allow_unresolved": True})
    assert generated.status_code == 200, generated.text
    report = (await api.get(generated.json()["last_generation"]["downloads"]["report"])).json()
    written = {f["cell_id"]: f for f in report["fields"]}
    assert written["p1.s0"]["written_value"] == message
    assert written["p1.s0"]["provenance"] == "USER"


# ADR-19: the subject comes from the slot's own label and the entity named in its clause.

@pytest.mark.parametrize("prefix,expected", [
    ("Il sottoscritto ", "person"),
    ("Il sottoscritto [[a]] con studio in ", None),
    ("Il sottoscritto [[a]] con studio in [[b]] PEC ", None),
    ("Il sottoscritto [[a]] nato a ", "person"),
    ("Il sottoscritto [[a]] nato a [[b]] codice fiscale ", "person"),
    ("in qualità di titolare della società ", "company"),
    ("in qualità di titolare della società [[a]] con sede in [[b]] P.IVA ", "company"),
    ("della società [[a]] con sede in [[b]]; il professionista [[c]] PEC ", "person"),
    ("della società [[a]]. Il sottoscritto dichiara: telefono ", None),
    ("residente in [[a]] forma giuridica ", "company"),
])
def test_the_owner_comes_from_the_label_and_the_entity_of_the_same_clause(prefix, expected):
    from app.compilation_attribution import clause_owner

    owner = clause_owner(prefix)
    assert (owner[0] if owner else None) == expected


def attribution_form():
    doc = Document()
    doc.add_paragraph("Il sottoscritto ____________ con studio in ____________ "
                      "PEC ____________ nato a ____________")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Il sottoscritto"
    table.cell(1, 0).text = "PEC"
    return build_global_input(inspect_docx(encoded(doc)), "alpha", [])["form"]


@pytest.mark.parametrize("cid,entity,old,new", [
    ("p0.s2", "company", "rejected", "not_determined"),   # PEC after the signatory's name.
    ("p0.s3", "company", "rejected", "rejected"),         # «nato a» is a person's datum.
    ("p0.s0", "company", "rejected", "rejected"),         # The signatory's own slot.
    ("t0.r1.c1", "company", "rejected", "not_determined"),  # Neutral row after the signatory.
])
def test_the_signatory_row_no_longer_types_every_later_datum(cid, entity, old, new):
    from app.compilation_attribution import check_source_target

    catalog = attribution_form()
    fact = {"subject": "Laboratorio Ostro S.r.l.", "entity": entity}
    assert check_source_target(cid, catalog, fact)["result"] == old
    assert check_source_target(cid, catalog, fact, clause_subjects=True)["result"] == new


# ADR-21: the signatory named in the request reaches the FORM-owned name question through the
# registry and its guard, not through fixed request sentences.

def signatory_data():
    doc = Document()
    doc.add_paragraph("Il sottoscritto ____________ nato a ____________ il ____________")
    doc.add_paragraph("chiede l'iscrizione all'elenco dei fornitori.")
    layout = inspect_docx(encoded(doc))
    catalog = build_global_input(layout, "alpha", [])["form"]
    payload = {"version": 12, "facts": {}, "fields": {}, "bindings": {}, "coverage": [],
               "clarifications": {}, "choice_groups": {}, "conditions": {}}
    data = initial_state(layout)
    data.update(catalog=catalog, generation_revision=3, dialogue_revision=1, generic_revision=1,
                backend_revision=13,
                audit=validate_global_proposal(json.dumps(payload), layout, "alpha", []),
                dialogue={"answers": {}, "user_values": {}},
                user_context=[{"kind": "recorded_request", "provenance": "USER", "user_quote": (
                    "Preparate la domanda; la firmerà Ilaria Venturini, presidente "
                    "della fondazione.")}])
    data["writable_ids"] = list(catalog["candidates"])
    return data, layout


def name_model(monkeypatch, value="Ilaria Venturini", verdict="SUPPORTED",
               quote="la firmerà Ilaria Venturini"):
    async def model(client, settings, body, timeout, **kwargs):
        sent = json.loads(body["messages"][1]["content"])
        if kwargs["response_schema"]["title"] == "RegisteredAnswers":
            slot = next(s["slot"] for s in sent["slots"] if s["kind"] == "value")
            raw = {"answers": [{"slot": slot, "action": "VALUE", "value": value,
                                "user_quote": quote}]}
        else:
            raw = {"checks": [{"slot": p["slot"], "result": "SUPPORTED", "scope_result": verdict}
                              for p in sent["proposals"]]}
        return json.dumps(raw), "fake", {}

    monkeypatch.setattr(registry, "get_ai_settings", adapter.get_ai_settings)
    monkeypatch.setattr(guard, "get_ai_settings", adapter.get_ai_settings)
    monkeypatch.setattr(registry, "request_model_content", model)


@pytest.mark.anyio
async def test_the_signatory_named_in_the_request_answers_the_name_question(
        provider, monkeypatch, tmp_path):  # noqa: F811
    from app.compilation_source_reuse import _selection

    data, layout = signatory_data()
    assert [q["key"] for q in registry.open_slots([], data)] == ["field:p0.s0"]
    name_model(monkeypatch)
    receipts = await registry.register_initial_decisions(data, [], tmp_path, layout=layout)
    assert receipts["field:p0.s0"]["value"] == "Ilaria Venturini"
    assert receipts.user_values["p0.s0"]["provenance"] == "USER"
    data["dialogue"] = {"answers": dict(receipts), "user_values": receipts.user_values}
    assert _selection(data, "p0.s0")[0] == "Ilaria Venturini"
    assert "p0.s0" not in scope.blocked_user_fields(data)


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["no_layout", "not_literal", "guard", "not_a_name"])
async def test_no_signatory_without_layout_literal_name_and_guard(
        provider, monkeypatch, tmp_path, change):  # noqa: F811
    data, layout = signatory_data()
    name_model(monkeypatch, **{"no_layout": {}, "not_literal": {"value": "Ilaria Ventura"},
                               "guard": {"verdict": "AMBIGUOUS"},
                               "not_a_name": {
                                   "value": "Ilaria Venturini, presidente",
                                   "quote": "la firmerà Ilaria Venturini, presidente"}}[change])
    receipts = await registry.register_initial_decisions(
        data, [], tmp_path, layout=None if change == "no_layout" else layout)
    assert dict(receipts) == {} and receipts.user_values == {}


def test_a_request_sentence_alone_no_longer_selects_the_signatory():
    from app.compilation_source_reuse import _selection, source_reuse_requested

    data, _ = signatory_data()
    data["user_context"][0].update(turn_id=1, user_quote="Il firmatario designato è Ilaria "
                                                         "Venturini.")
    assert _selection(data, "p0.s0") is None and not source_reuse_requested(data)
