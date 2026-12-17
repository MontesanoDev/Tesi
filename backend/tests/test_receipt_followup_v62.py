"""v6.2 (17 December 2026, ADR-29): implied receipts, verified instructions, the FORM heading.

Development runs of 16 December, read again on the saved sessions without model calls:

- a designation confirmed the clause of its own decision with an implied receipt, which the
  turn's pass withdrew and never implied again: the values were recorded and never written;
- a designation stitched from whole sentences was accepted by the guard, then refused because
  its proof was computed on the literal stretch instead of the reply the guard checked;
- the implied receipts were computed only after a USER reply, so a clause the initial request
  already covered opened the dialogue as an open question;
- words naming the FORM itself (its heading) were read as a decision of the request.

Every form, request, person and clause here is invented for the test: no text of a benchmark
form, request or source format is used.
"""

from copy import deepcopy

import pytest
from test_initial_request_v61 import OPTION, STATED, case
from test_v6_generic_mechanisms import _clause_session, _signer_clause

from app import compilation_conversation as conversation
from app import compilation_decision_registry as registry
from app.compilation_chat import ClarificationReply
from app.compilation_global_dialogue import instruction_verified
from app.compilation_global_sessions import imply_before_first_question
from app.compilation_scope_review import proof, scope_receipt, target, valid_receipt
from app.compilation_user_decisions import (
    covering_span,
    decision_questions,
    imply_clause,
    reimply_clauses,
)

DESIGNATION = "Indico Anna Riva e Bruno Sala."
NAMES = {"k2.s0": "Anna Riva", "k3.s0": "Bruno Sala"}


def _designated(revision=1):
    """A written designation whose clause holds an open MODEL condition (m1)."""
    data = _clause_session()
    data.update(dialogue_state_revision=1, generation_revision=3)
    if revision:
        data["receipt_followup_revision"] = revision
    [question] = decision_questions(data)
    record = {"action": "VALUE", "provenance": "USER", "user_quote": DESIGNATION,
              "key": question["key"]}
    assert imply_clause(data, question, record) == ["m1"]
    answers = data["dialogue"]["answers"]
    for cid, value in NAMES.items():
        reply = {"action": "VALUE", "user_quote": DESIGNATION, "value": value}
        answers["field:" + cid] = {**reply, "provenance": "USER", "origin": "decision",
                                   "decision_key": question["key"],
                                   **scope_receipt(data, "field:" + cid, [cid], reply)}
        data["dialogue"]["user_values"][cid] = {"value": value, "provenance": "USER",
                                                "origin": "decision",
                                                "decision_key": question["key"]}
    answers[question["key"]] = {**record, "write_authorized": True, "written_fields": NAMES,
                                "form_evidence": question["form_evidence"]}
    return data, question["key"]


def _valid(data):
    answers = data["dialogue"]["answers"]
    return {cid: valid_receipt(data, "field:" + cid, answers["field:" + cid], cid)
            for cid in NAMES}


# A. The clause receipt of a written decision survives the turn's pass.

def test_a_written_designation_keeps_its_clause_after_the_turn():
    data, key = _designated()
    assert _valid(data) == {"k2.s0": True, "k3.s0": True}
    covered = conversation.imply_all(data)
    assert covered["implied_clauses"] == ["m1"]
    assert data["dialogue"]["answers"]["condition:m1"]["implied_by"] == key
    assert _valid(data) == {"k2.s0": True, "k3.s0": True}
    # The next turn withdraws and implies it again, unchanged.
    receipt = deepcopy(data["dialogue"]["answers"]["condition:m1"])
    conversation.imply_all(data)
    assert data["dialogue"]["answers"]["condition:m1"] == receipt


def test_the_v6_1_pass_still_withdraws_the_clause_receipt():
    data, _ = _designated(revision=None)
    conversation.imply_label_receipts(data)  # the first step of every v6.1 turn
    assert "condition:m1" not in data["dialogue"]["answers"]
    assert _valid(data) == {"k2.s0": False, "k3.s0": False}
    assert reimply_clauses(data) == []


@pytest.mark.parametrize("withdraw", ["values", "refused", "not_written"])
def test_a_withdrawn_decision_implies_nothing(withdraw):
    data, key = _designated()
    answers = data["dialogue"]["answers"]
    if withdraw == "values":
        data["dialogue"]["user_values"].clear()
    elif withdraw == "refused":
        answers[key] = {"action": "UNKNOWN", "provenance": "USER", "user_quote": "Non so.",
                        "write_authorized": False}
    else:
        answers[key]["write_authorized"] = False
    del answers["condition:m1"]
    assert reimply_clauses(data) == []
    assert "condition:m1" not in answers


def test_an_excluded_clause_is_never_reopened_by_its_decision():
    data, _ = _designated()
    data["dialogue"]["answers"]["condition:m1"] = {"action": "CONDITION_FALSE",
                                                   "applies": False, "provenance": "USER"}
    assert reimply_clauses(data) == []
    assert data["dialogue"]["answers"]["condition:m1"]["applies"] is False


# B. A free instruction is proved on the reply the guard checked.

MESSAGE = ("Indico Anna Riva per la segreteria. Il resto resta invariato. "
           "Bruno Sala seguirà la contabilità.")


def _instruction(revision=1):
    data, _ = _designated(revision)
    [slot] = decision_questions(_clause_session())
    checked = ClarificationReply(slot=1, action="VALUE", user_quote=(
        "Indico Anna Riva per la segreteria. Bruno Sala seguirà la contabilità."),
        value="Anna Riva; Bruno Sala")
    span = covering_span(MESSAGE, checked.user_quote)
    assert span == MESSAGE  # the stretch that holds both sentences
    reply = checked.model_copy(update={"user_quote": span})
    verified = {1: proof(target(data, slot["key"], slot["field_ids"]), checked)}
    return data, slot, reply, checked, verified


def test_a_stitched_instruction_keeps_the_guard_proof():
    data, slot, reply, checked, verified = _instruction()
    assert instruction_verified(data, slot, reply, checked, verified)
    assert instruction_verified(data, slot, checked, checked, verified)


def test_an_instruction_without_the_guard_proof_is_still_refused():
    data, slot, reply, checked, _ = _instruction()
    assert not instruction_verified(data, slot, reply, checked, {1: "forged"})
    assert not instruction_verified(data, slot, reply, checked, {})
    other = checked.model_copy(update={"value": "Carlo Gatti"})
    verified = {1: proof(target(data, slot["key"], slot["field_ids"]), other)}
    assert not instruction_verified(data, slot, reply, checked, verified)


def test_the_v6_1_profile_proves_the_rewritten_quote():
    data, slot, reply, checked, verified = _instruction(revision=None)
    assert not instruction_verified(data, slot, reply, checked, verified)


# D. What the request's receipts imply exists before the first question.

def _request_signer(monkeypatch, revision=1):
    """The signatory named in the request; the clause of the signatory's data is open."""
    data = _signer_clause(monkeypatch, ["n.s0"])
    del data["dialogue"]["answers"]["condition:c1"]
    data["dialogue"]["answers"]["field:n.s0"] = {
        "action": "VALUE", "provenance": "USER", "origin": "initial_request",
        "user_quote": "Firma Ugo Neri.", "value": "Ugo Neri", "affected_fields": ["n.s0"]}
    if revision:
        data["receipt_followup_revision"] = revision
    return data


def test_a_clause_covered_by_the_request_is_not_the_first_question(monkeypatch):
    data = _request_signer(monkeypatch)
    covered = imply_before_first_question(data)
    assert covered == {"implied_entities": ["Il firmatario"]}
    receipt = data["dialogue"]["answers"]["condition:c1"]
    assert receipt["implied_by"] == "field:n.s0"
    assert receipt["affected_fields"] == ["n.s0", "n.s1", "n.s2"]
    # Announced at the first reply, as at any turn that implies it; then never again.
    assert "announced_implied_entities" not in data["dialogue"]
    assert conversation.imply_all(data)["implied_entities"] == ["Il firmatario"]
    assert conversation.imply_all(data)["implied_entities"] == []


def test_nothing_is_implied_before_the_first_question_without_the_revision(monkeypatch):
    data = _request_signer(monkeypatch, revision=None)
    assert imply_before_first_question(data) == {}
    assert "condition:c1" not in data["dialogue"]["answers"]


def test_nothing_is_implied_without_receipts_of_the_request(monkeypatch):
    data = _request_signer(monkeypatch)
    data["dialogue"]["answers"].clear()
    assert imply_before_first_question(data) == {}
    assert data["dialogue"]["answers"] == {}


# E. The FORM's own heading never states a decision of the request.

HEADING = "AVVISO PER LA RACCOLTA DI ADESIONI DEGLI ENTI DEL TERZO SETTORE"
CLAUSE = "quale soggetto che presenta la presente raccolta di adesioni"


def _headed(revision=1):
    data, _ = case()
    blocks = data["catalog"]["blocks"]
    blocks.insert(0, {"id": "intestazione", "paragraphs": [
        {"id": "paragraph:h1", "text": HEADING}]})
    data["user_context"][0]["user_quote"] = (
        "Compila la raccolta di adesioni per la Cooperativa Ginestra, che aderisce come ente "
        "capofila della rete di cooperative.")
    if revision:
        data["receipt_followup_revision"] = revision
    return data


def test_the_heading_is_found_before_the_first_destination():
    data = _headed()
    heading = registry.form_heading(data)
    assert heading[0] == HEADING
    hosts = {c["context_id"] for c in data["catalog"]["candidates"].values()}
    assert not {p["id"] for b in data["catalog"]["blocks"] for p in b["paragraphs"]
                if p["text"] in heading} & hosts


def test_words_naming_the_form_do_not_state_a_clause():
    assert registry.indicated_in_request(_headed(), CLAUSE, [OPTION]) == ""
    # v6.1 read the form's name as the decision.
    assert registry.indicated_in_request(_headed(revision=None), CLAUSE, [OPTION]) != ""


def test_a_choice_stated_in_the_request_is_still_proposed():
    others = ["Socio lavoratore di una cooperativa", "Ente aderente a un consorzio di bonifica"]
    assert registry.indicated_in_request(_headed(), OPTION, others) == STATED
    data = _headed()
    data["user_context"][0]["user_quote"] = "Compila la raccolta di adesioni. " + STATED + "."
    assert registry.indicated_in_request(data, OPTION, others) == STATED


def test_a_clause_inside_the_heading_is_not_excluded_by_itself():
    data = _headed()
    data["catalog"]["blocks"][0]["paragraphs"].append({"id": "paragraph:h2", "text": OPTION})
    others = ["Socio lavoratore di una cooperativa"]
    assert registry.indicated_in_request(data, OPTION, others) == STATED
