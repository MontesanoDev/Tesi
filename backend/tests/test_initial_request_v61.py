"""v6.1 (16 December 2026, ADR-28): a decision stated in the initial request is not asked again.

Development runs of 15-16 December: a participation stated in the request was registered, then
the registry's own receipts re-derived the audit and the receipt's scope proof no longer
matched; the dialogue opened by asking the same decision as an open question. When the
registry did not read the decision at all (a truncated call), it was asked as an open choice.

Every form, request and clause here is invented for the test: no text of a benchmark form,
request or source format is used.
"""

import json
from copy import deepcopy

import pytest
from docx import Document
from test_compilation_catalog import encoded, native_checkbox
from test_compilation_global_sessions import provider  # noqa: F401
from test_generic_v5 import QUOTE as CHOICE_QUOTE
from test_generic_v5 import fake_model, session_data

from app import compilation_branch_evidence as branches
from app import compilation_decision_registry as registry
from app import compilation_global_dialogue as dialogue
from app import compilation_scope_review as scope
from app.compilation_chat import ClarificationReply
from app.compilation_global import build_global_input, validate_global_proposal
from app.compilation_global_dialogue import condition_receipts, question_pool
from app.docx_templates import inspect_docx
from app.generation import GenerationError, GenerationTruncatedError

OPTION = "Ente capofila di una rete di cooperative sociali"
REQUEST = ("Prepara l'istanza per la Cooperativa Ginestra, che aderisce come ente capofila "
           "della rete di cooperative. Firma la presidente Marta Neri.")
STATED = "che aderisce come ente capofila della rete di cooperative"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def case():
    doc = Document()
    doc.add_paragraph("IN QUALITÀ DI")
    for option, text in [("Socio lavoratore di una cooperativa", "Matricola: ________"),
                         (OPTION, "Denominazione della rete: ________"),
                         ("Ente aderente a un consorzio di bonifica", None)]:
        p = doc.add_paragraph()
        native_checkbox(p, legacy=False, checked=False)
        p.add_run(" " + option)
        if text:
            doc.add_paragraph(text)
    doc.add_paragraph("Sede dell'ente capofila: ________")
    doc.add_paragraph("CHIEDE")
    layout = inspect_docx(encoded(doc))
    catalog = build_global_input(layout, "alpha", [])["form"]
    conditions = {"rete": {
        "form": {"paragraph_id": "paragraph:3", "quote": OPTION}, "aspect": "participation",
        "operator": "semantic", "fact_ids": [], "reason": "Ramo della rete",
        "scope": [{"kind": "candidate", "id": c} for c in ["p4.s0", "p6.s0"]]}}
    payload = {"version": 12, "facts": {}, "fields": {}, "bindings": {}, "coverage": [],
               "clarifications": {}, "choice_groups": {}, "conditions": conditions}
    audit = validate_global_proposal(json.dumps(payload), layout, "alpha", [])
    for cid, label, quote in [("p4.s0", "Denominazione della rete",
                               "Denominazione della rete: ________"),
                              ("p6.s0", "Sede dell'ente capofila",
                               "Sede dell'ente capofila: ________")]:
        field = next(f for f in audit["fields"] if f["candidate_id"] == cid)
        field.update(label=label, form_evidence={"paragraph_id": "paragraph:" + cid[1],
                                                 "quote": quote})
    data = {"generation_revision": 3, "hold_resolution_revision": 1,
            "initial_request_revision": 1, "catalog": catalog, "audit": audit,
            "writable_ids": list(catalog["candidates"]),
            "user_context": [{"kind": "recorded_request", "provenance": "USER",
                              "user_quote": REQUEST}],
            "dialogue": {"answers": {}, "user_values": {}}, "validated": deepcopy(audit)}
    return data, layout


def derive(data, layout):
    """As refreshed_audit: every derivation starts from the validated MODEL output."""
    fresh = deepcopy(data["validated"])
    return {**data, "audit": branches.reconcile_branches({**data, "audit": fresh}, layout,
                                                         "alpha", [])}


def applicability(data):
    return [q for q in question_pool(data) if q["kind"] == "applicability"]


def registered(data, layout, origin="initial_request"):
    """The receipt the registry stores for the request (or a dialogue reply without origin)."""
    [slot] = applicability(data)
    reply = ClarificationReply(slot=1, action="CONDITION_TRUE", user_quote=STATED)
    record = {"action": "CONDITION_TRUE", "user_quote": STATED, "provenance": "USER",
              "ambiguity_check": "SEMANTIC_GUARD", "label": slot["label"], "applies": True,
              "question": "Condizione del modulo: " + slot["condition"],
              "affected_fields": list(slot["field_ids"]),
              "scope_validation": scope.proof(scope.target(data, slot["key"],
                                                           slot["field_ids"]), reply)}
    if origin:
        record["origin"] = origin
    data["dialogue"]["answers"].update(condition_receipts(data, slot, record, reply))
    return derive(data, layout)


def rederived(origin="initial_request", flag=True):
    """The receipt's destinations change after it was stored (here: a FORM label)."""
    data, layout = case()
    if not flag:
        data.pop("initial_request_revision")
    after = registered(data, layout, origin)
    assert applicability(after) == []
    changed = deepcopy(after)
    field = next(f for f in changed["validated"]["fields"] if f["candidate_id"] == "p6.s0")
    field["label"] = "Sede legale dell'ente capofila"
    return derive(changed, layout)


def receipt_valid(data):
    receipt = data["dialogue"]["answers"]["condition:rete"]
    return all(scope.valid_receipt(data, "condition:rete", receipt, cid)
               for cid in receipt["affected_fields"])


# The receipt of the request follows the re-derived audit.

def test_a_request_receipt_follows_the_rederived_audit_and_is_not_asked_again():
    data = rederived()
    assert not receipt_valid(data)  # The proof no longer matches: v6 asked again.
    assert registry.anchor_initial_receipts(data) is True
    assert receipt_valid(data)
    assert data["dialogue"]["answers"]["condition:rete"]["scope_anchor"] == "initial_request"
    assert applicability(data) == []
    assert not {"p4.s0", "p6.s0"} & scope.blocked_source_fields(data)
    assert registry.anchor_initial_receipts(data) is False  # Stable: nothing left to do.


def test_the_v6_profile_still_asks_the_stale_request_receipt_again():
    data = rederived(flag=False)
    assert registry.anchor_initial_receipts(data) is False
    [slot] = applicability(data)
    assert slot.get("stale_receipt")


def test_a_dialogue_confirmation_is_never_reanchored():
    data = rederived(origin=None)
    assert registry.anchor_initial_receipts(data) is False
    [slot] = applicability(data)
    assert slot.get("stale_receipt")  # Asked again, saying why, as before.


def test_a_request_receipt_also_covers_destinations_derived_after_it():
    data = rederived()
    receipt = data["dialogue"]["answers"]["condition:rete"]
    receipt["affected_fields"] = ["p4.s0"]  # Registered before the second destination.
    assert registry.anchor_initial_receipts(data) is True
    assert set(receipt["affected_fields"]) == {"p4.s0", "p6.s0"}
    assert receipt_valid(data) and applicability(data) == []


def test_a_request_choice_follows_the_audit_but_never_after_its_condition_changed():
    data = session_data()
    data["initial_request_revision"] = 1
    record = {"action": "VALUE", "user_quote": CHOICE_QUOTE, "value": CHOICE_QUOTE,
              "selected_options": [2], "provenance": "USER", "origin": "initial_request",
              "ambiguity_check": "SEMANTIC_GUARD"}
    record.update(scope.scope_receipt(data, "choice:g", ["p1.cb0", "p2.cb0"], record))
    data["dialogue"]["answers"]["choice:g"] = record
    option = next(f for f in data["audit"]["fields"] if f["candidate_id"] == "p2.cb0")
    option["label"] = "Adesione come capofila (riformulata)"  # Its destination changed.
    assert not scope.valid_receipt(data, "choice:g", record, "p2.cb0")
    blocked = deepcopy(data)
    assert registry.anchor_initial_receipts(data) is True
    assert scope.valid_receipt(data, "choice:g", record, "p2.cb0")
    # A condition it saw, excluded later by the USER, keeps the choice invalid.
    receipt = blocked["dialogue"]["answers"]["choice:g"]
    receipt["checked_conditions"] = {"rete": {}}
    blocked["dialogue"]["answers"]["condition:rete"] = {
        "action": "CONDITION_FALSE", "applies": False, "user_quote": "no"}
    assert registry.anchor_initial_receipts(blocked) is False


@pytest.mark.parametrize("seen, now, stands", [
    ({}, {}, True),
    ({"c": {}}, {"condition:c": {"action": "CONDITION_TRUE", "applies": True,
                                 "user_quote": "sì"}}, True),
    ({"c": {}}, {"condition:c": {"action": "CONDITION_FALSE", "applies": False,
                                 "user_quote": "no"}}, False),
    ({"c": {}}, {"condition:c": {"action": "SKIP", "user_quote": "dopo"}}, False),
    ({"c": {"action": "CONDITION_TRUE", "applies": True, "user_quote": "sì"}},
     {"condition:c": {"action": "CONDITION_FALSE", "applies": False, "user_quote": "no"}},
     False),
])
def test_only_unchanged_or_newly_confirmed_conditions_keep_a_choice(seen, now, stands):
    assert registry._seen_stands(now, seen) is stands


# A decision the registry missed is proposed as already given, in the request's words.

def test_the_request_excerpt_stating_a_clause_is_found():
    data, _ = case()
    others = ["Socio lavoratore di una cooperativa", "Ente aderente a un consorzio di bonifica"]
    assert registry.indicated_in_request(data, OPTION, others) == STATED


@pytest.mark.parametrize("request_text", [
    "Prepara l'istanza per la Cooperativa Ginestra, che non aderisce come ente capofila "
    "della rete di cooperative.",                                     # negated
    "Prepara l'istanza per la Cooperativa Ginestra. Firma Marta Neri.",  # not stated
    "Prepara l'istanza per l'Ente Capofila Ginestra, socio di una cooperativa.",  # name only
])
def test_no_excerpt_when_the_request_does_not_state_the_clause(request_text):
    data, _ = case()
    data["user_context"][0]["user_quote"] = request_text
    assert registry.indicated_in_request(data, OPTION, ["Socio lavoratore di una "
                                                        "cooperativa"]) == ""


def test_no_excerpt_when_another_clause_says_the_same_words():
    data, _ = case()
    confusable = ["Ente capofila di una rete di imprese artigiane"]
    data["user_context"][0]["user_quote"] = "Aderiamo come ente capofila di una rete."
    assert registry.indicated_in_request(data, OPTION, confusable) == ""


def test_an_open_clause_stated_in_the_request_is_asked_as_already_given():
    data, _ = case()
    [slot] = applicability(data)
    compact = dialogue.compact_context(data, [slot])
    assert compact["indicated"] == {slot["key"]: {"quote": STATED}}
    text, shown = dialogue.compact_question(slot, "", compact)
    assert text.startswith(f"Hai indicato «{STATED}» nella richiesta iniziale: confermi che "
                           f"vale «{OPTION}»?")
    assert "Nel vostro caso" not in text and text.count("?") == 1


def test_the_v6_profile_keeps_the_open_question():
    data, _ = case()
    data.pop("initial_request_revision")
    [slot] = applicability(data)
    compact = dialogue.compact_context(data, [slot])
    assert compact["indicated"] == {}
    assert not dialogue.compact_question(slot, "", compact)[0].startswith("Hai indicato")


def test_an_open_choice_stated_in_the_request_proposes_its_option():
    data = session_data()
    data["initial_request_revision"] = 1
    [slot] = [q for q in question_pool(data) if q["kind"] == "choice"]
    compact = dialogue.compact_context(data, [slot])
    stated = CHOICE_QUOTE + " con altri due enti"  # The whole clause of the request.
    assert compact["indicated"][slot["key"]] == {"quote": stated, "option": 2}
    text, _ = dialogue.compact_question(slot, "", compact)
    assert text.startswith(f"Hai indicato «{stated}» nella richiesta iniziale: confermi "
                           "l'opzione 2) Adesione come capofila di una cordata?")
    assert "1) Adesione come ente individuale" in text  # The other option stays visible.


# A failed reading of the request is repeated once, never a refused one.

@pytest.mark.anyio
async def test_a_truncated_reading_of_the_request_is_repeated_with_a_larger_budget(
        provider, monkeypatch, tmp_path):  # noqa: F811
    data = session_data()
    data["initial_request_revision"] = 1
    calls = fake_model(monkeypatch)
    model, budgets = registry.request_model_content, []

    async def truncated_once(client, settings, body, timeout, **kwargs):
        if kwargs["response_schema"]["title"] == "RegisteredAnswers":
            budgets.append(body["max_tokens"])
            if len(budgets) == 1:
                raise GenerationTruncatedError(body["max_tokens"], body["max_tokens"])
        return await model(client, settings, body, timeout, **kwargs)

    monkeypatch.setattr(registry, "request_model_content", truncated_once)
    receipts = await registry.register_initial_decisions(data, [], tmp_path)
    assert receipts["choice:g"]["selected_options"] == [2]
    assert budgets[1] == 2 * budgets[0] and len(calls) == 2  # Registry once, then the guard.
    folder = tmp_path / "initial-decisions"
    assert (folder / "error.txt").read_text().strip() == "GenerationTruncatedError"
    assert json.loads((folder / "request-2.json").read_text())["max_tokens"] == budgets[1]


@pytest.mark.anyio
@pytest.mark.parametrize("flag, error", [
    (False, GenerationTruncatedError(768, 768)),
    (True, GenerationError("Il servizio ha rifiutato la richiesta (402)")),
])
async def test_no_second_reading_without_the_revision_or_after_a_refusal(
        provider, monkeypatch, tmp_path, flag, error):  # noqa: F811
    data = session_data()
    if flag:
        data["initial_request_revision"] = 1
    fake_model(monkeypatch)
    sent = []

    async def failing(client, settings, body, timeout, **kwargs):
        sent.append(body)
        raise error

    monkeypatch.setattr(registry, "request_model_content", failing)
    receipts = await registry.register_initial_decisions(data, [], tmp_path)
    assert dict(receipts) == {} and len(sent) == 1
