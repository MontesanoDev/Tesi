"""v6 (ADR-22…ADR-27): generic mechanisms on invented sources and forms.

Every source below is invented for these tests, in layouts chosen to differ from the
project sources: prose sentences, pipe tables with other column names, «Etichetta: Nome»
cards. Nothing here quotes a benchmark form, request or source.
"""

from datetime import date

import pytest

from app.compilation_conversation import imply_option_identity
from app.compilation_global_dialogue import (
    COMPACT_QUESTIONS,
    PARTIAL_EXIT,
    compact_message,
    compact_question,
)
from app.compilation_person_cards import (
    attribute_of,
    cards,
    holders,
    person,
    reference_date,
    role_valid,
    same_role,
)
from app.compilation_reply_guard import closed_assent
from app.compilation_user_decisions import box_assent, designation_values

_META = {"chunk_index": 0, "source_name": "fonte-sintetica.md", "role": "source",
         "scope": "project", "project_id": "prova", "category": "company"}
PROSE = {**_META, "chunk_id": 1, "file_id": "f1", "content": (
    "Organigramma della cooperativa Alfa Servizi\n\n"
    "Carla Bianchi, nata a Torino il 3 aprile 1979, codice fiscale BNCCRL79D43L219K, "
    "è amministratore delegato dal 1° gennaio 2024.\n")}
TABLE = {**_META, "chunk_id": 2, "file_id": "f2", "content": (
    "Tabella del personale tecnico\n\n"
    "| Nominativo | Nato il | Cod. fiscale | Ruolo |\n|---|---|---|---|\n"
    "| Paolo Neri | 12/02/1980 | NREPLA80B12F205Z | direttore tecnico dal 01/03/2020 |\n"
    "| Mario Verdi | 05/05/1970 | VRDMRA70E05H501X | amministratore unico dal 2015 al "
    "31/12/2025 |\n")}
CARD = {**_META, "chunk_id": 3, "file_id": "f3", "content": (
    "Scheda: Ing. Sara Gialli\n"
    "- Luogo e data di nascita: Pisa, 21/07/1988\n"
    "- C.F. (personale): GLLSRA88L61G702P\n"
    "- Albo: Ordine degli Ingegneri della provincia di Pisa\n"
    "- Iscrizione n.: 1234\n")}
SOURCES = [PROSE, TABLE, CARD]
REFERENCE = date(2026, 3, 1)


def _card(source, name):
    return next(c for c in cards(source) if name in c["name"])


@pytest.mark.parametrize(("source", "name", "expected"), [
    (PROSE, "Carla Bianchi", {"birth": "Torino", "cf": "BNCCRL79D43L219K"}),
    (TABLE, "Paolo Neri", {"date": "12/02/1980", "cf": "NREPLA80B12F205Z"}),
    (CARD, "Sara Gialli", {"birth": "Pisa", "date": "21/07/1988", "cf": "GLLSRA88L61G702P",
                           "number": "1234"}),
])
def test_a_person_card_is_read_from_prose_tables_and_labelled_blocks(source, name, expected):
    card = _card(source, name)
    assert {k: card["attributes"][k]["value"] for k in expected} == expected


@pytest.mark.parametrize(("label", "key"), [
    ("Cod. fiscale", "cf"), ("C.F. (personale)", "cf"), ("Nato il", "date"),
    ("Luogo e data di nascita", "birth_place_date"), ("Albo", "order"),
    ("Iscrizione n.", "number"), ("Codice fiscale della società", None),
])
def test_attribute_labels_accept_qualifiers_but_not_another_subject(label, key):
    assert attribute_of(label) == key


def test_role_dates_and_cessation_decide_validity_at_the_reference_date():
    neri = _card(TABLE, "Paolo Neri")["roles"][0]
    verdi = _card(TABLE, "Mario Verdi")["roles"][0]
    assert neri["start"] == "2020-03-01" and role_valid(neri, REFERENCE)
    assert verdi["end"] == "2025-12-31" and not role_valid(verdi, REFERENCE)
    assert role_valid(verdi, date(2025, 6, 1))
    bianchi = _card(PROSE, "Carla Bianchi")["roles"][0]
    assert not role_valid(bianchi, date(2023, 12, 31)) and role_valid(bianchi, REFERENCE)


def test_holders_use_the_domain_role_valid_at_the_reference_date():
    def names(role, when=REFERENCE):
        return [found["name"] for found, _ in holders(SOURCES, role, when)]

    assert names("Direttore Tecnico") == ["Paolo Neri"]
    assert names("amministratore delegato") == ["Carla Bianchi"]
    assert names("Amministratore unico") == []  # ceased on 31/12/2025
    assert names("Amministratore unico", date(2025, 1, 10)) == ["Mario Verdi"]
    assert same_role("Legale rappresentante", "rappresentante legale")
    assert not same_role("amministratore delegato", "amministratore unico")


def test_homonyms_with_different_tax_codes_give_no_person():
    other = {**_META, "chunk_id": 9, "file_id": "f9", "content": (
        "Paolo Neri, nato a Siena il 1 maggio 1990, codice fiscale NREPLA90E01I726Q, "
        "è socio della cooperativa.\n")}
    assert person([TABLE], "Paolo Neri") is not None
    assert person([TABLE, other], "Paolo Neri") is None


def test_the_reference_date_comes_from_the_users_request_or_today():
    asked = {"user_context": [{"provenance": "USER",
                               "user_quote": "usa i dati aggiornati alla data del 1 marzo 2026"}]}
    assert reference_date(asked) == REFERENCE
    assert reference_date({"user_context": []}, today=date(2030, 1, 2)) == date(2030, 1, 2)


def test_a_designation_is_split_on_the_lines_with_literal_spans_of_the_reply():
    reply = ("Indico Anna Riva per i rilievi, Bruno Sala per il collaudo, "
             "Ciro Tosi per la sicurezza")
    values = designation_values(reply, ["l1", "l2"])
    assert values == {"l1": "Anna Riva per i rilievi, Bruno Sala per il collaudo",
                      "l2": "Ciro Tosi per la sicurezza"}
    assert all(v in reply for v in values.values())
    assert designation_values("Ciro Tosi", ["l1", "l2", "l3"]) == {"l1": "Ciro Tosi"}


@pytest.mark.parametrize(("quote", "message", "alone", "ticked"), [
    ("sì", "", True, True),
    ("Confermo", "", True, True),
    ("Anna Riva", "Anna Riva. Confermo la dichiarazione sugli incaricati.", True, True),
    ("Anna Riva", "Anna Riva. Confermo la dichiarazione sugli incaricati.", False, False),
    ("Anna Riva", "Anna Riva. Non confermo la dichiarazione.", True, False),
    ("Anna Riva", "Anna Riva.", True, False),
])
def test_a_declaration_box_needs_an_explicit_assent(quote, message, alone, ticked):
    assert bool(box_assent(quote, message, alone=alone)) is ticked


@pytest.mark.parametrize(("reply", "accepted"), [
    ("sì", True), ("Confermo", True), ("Sì, è proprio l'indirizzo operativo.", True),
    ("sì, ma solo per il primo", False), ("Sì, firma Ugo Neri", False), ("no", False),
])
def test_a_closed_question_accepts_yes_and_a_coherent_precision(reply, accepted):
    question = ("Inserisco Indirizzo operativo «Via dei Mille 3»? Sì: li scrivo nel modulo; no: "
                "restano vuoti.")
    assert closed_assent(reply, question) is accepted


def test_the_compact_message_has_at_most_six_lines_and_the_partial_exit():
    compact = {"people": [("firma", "Ugo Neri")], "documented": 7, "labels": {
        "condition:a": ["Indirizzo operativo «Via dei Mille 3»"]}, "topics": {
        "condition:a": "conferma di Indirizzo operativo", "field:x": "luogo e data",
        "decision:d": "dichiarazioni", "decision:e": "esecutori", "choice:c": "forma"}}
    slot = {"key": "condition:a", "kind": "applicability", "condition": "sede operativa",
            "question": "", "slot": 1}
    text, shown = compact_question(slot, "", compact)
    assert text.startswith("Inserisco Indirizzo operativo «Via dei Mille 3»?")
    assert shown == {"destinations_shown": True}
    pool = [{"key": k} for k in compact["topics"]]
    slots = [{**slot, "question": text}] * COMPACT_QUESTIONS
    message = compact_message("", slots, pool, compact, 7)
    lines = message.splitlines()
    assert len(lines) <= 6 and lines[-1] == PARTIAL_EXIT
    assert "Ugo Neri" in lines[0] and lines[-2].startswith("Poi restano:")
    assert "non dimostra" not in message


def _option_session():
    """A FORM with a two-option single choice; the first option carries a name slot."""
    paragraphs = [
        {"id": "o1", "text": "[ ] impresa individuale"},
        {"id": "r1", "text": "con titolare:"},
        {"id": "n1", "text": "nome [[n1.s0]]", "text_with_fields": "nome [[n1.s0]]"},
        {"id": "d1", "text": "dichiara di accettare le condizioni [[d1.s0]]"},
        {"id": "o2", "text": "[ ] consorzio"},
        {"id": "n2", "text": "consorziata [[n2.s0]]"},
    ]
    candidates = {"o1.cb0": {"type": "checkbox", "context_id": "o1"},
                  "o2.cb0": {"type": "checkbox", "context_id": "o2"},
                  "n1.s0": {"type": "text", "context_id": "n1"},
                  "d1.s0": {"type": "text", "context_id": "d1"},
                  "n2.s0": {"type": "text", "context_id": "n2"}}
    conditions = {
        "c_holder": {"result": "unknown", "form_evidence": {"paragraph_id": "r1",
                                                            "quote": "con titolare:"}},
        "c_accept": {"result": "unknown", "form_evidence": {
            "paragraph_id": "d1", "quote": "dichiara di accettare le condizioni"}},
        "c_member": {"result": "unknown", "form_evidence": {"paragraph_id": "n2",
                                                            "quote": "consorziata"}},
    }
    fields = [{"candidate_id": "n1.s0", "conditions": ["c_holder"]},
              {"candidate_id": "d1.s0", "conditions": ["c_accept"]},
              {"candidate_id": "n2.s0", "conditions": ["c_member"]}]
    receipt = {"action": "VALUE", "provenance": "USER", "selected_options": [1],
               "user_quote": "siamo un'impresa individuale"}
    return {"dialogue_coverage_revision": 1, "generation_revision": 3,
            "catalog": {"blocks": [{"paragraphs": paragraphs}], "candidates": candidates},
            "audit": {"fields": fields, "conditions": conditions, "choice_groups": {
                "g": {"options": {"o1.cb0": {}, "o2.cb0": {}}}}},
            "dialogue": {"answers": {"choice:g": receipt}}}


def test_a_chosen_option_authorizes_its_identifying_data_but_not_its_declarations():
    data = _option_session()
    assert imply_option_identity(data) == ["con titolare:"]
    answers = data["dialogue"]["answers"]
    assert answers["condition:c_holder"]["implied_by"] == "choice:g"
    assert answers["condition:c_holder"]["affected_fields"] == ["n1.s0"]
    assert "condition:c_accept" not in answers  # a declaration keeps its own question
    assert "condition:c_member" not in answers  # the option not chosen authorizes nothing


def test_without_the_v6_profile_a_chosen_option_implies_nothing():
    data = _option_session()
    data.pop("dialogue_coverage_revision")
    assert imply_option_identity(data) == []


def _role_session(role_line, subject, grounded):
    paragraphs = [{"id": "r", "text": role_line}, {"id": "n", "text": "nome [[n.s0]]"}]
    facts = {"f1": {"id": "f1", "entity": "person", "subject": subject, "value": subject,
                    "validation": "GROUNDED_PROPOSAL", "source_evidence": []}}
    error = "Ruolo FORM esterno al contesto del candidate"
    field = ({"candidate_id": "n.s0", "validation": "GROUNDED_PROPOSAL", "fact_id": "f1",
              "validation_errors": []} if grounded else
             {"candidate_id": "n.s0", "validation": "REVIEW_REQUIRED", "proposal": {
                 "fact_id": "f1"}, "validation_errors": [error],
              "subject_binding": {"validation_errors": [error]}})
    data = {"dialogue_coverage_revision": 1,
            "user_context": [{"provenance": "USER",
                              "user_quote": "dati riferiti al 1 marzo 2026"}],
            "catalog": {"blocks": [{"paragraphs": paragraphs}],
                        "candidates": {"n.s0": {"type": "text", "context_id": "n"}}}}
    return data, {"facts": facts}, {"n.s0": field}


def test_a_form_role_links_the_person_who_holds_it_at_the_reference_date():
    from app.compilation_source_reuse import role_holder_pass

    data, audit, fields = _role_session("Direttore tecnico dell'impresa:", "Paolo Neri", False)
    assert role_holder_pass(data, audit, fields, {2: TABLE}) == 1
    recovered = fields["n.s0"]
    assert recovered["proposal_grounding"] == "GROUNDED_PROPOSAL"
    assert recovered["proposed_value"] == "Paolo Neri" and not recovered["validation_errors"]
    assert recovered["role_holder"]["roles"] == ["direttore_tecnico"]


def test_a_role_ceased_before_the_reference_date_vetoes_the_link():
    from app.compilation_source_reuse import role_holder_pass

    data, audit, fields = _role_session("Amministratore unico:", "Mario Verdi", True)
    assert role_holder_pass(data, audit, fields, {2: TABLE}) == 1
    assert fields["n.s0"]["validation"] == "REJECTED"
    assert "Ruolo non valido alla data di riferimento" in fields["n.s0"]["validation_errors"]


def test_a_role_held_by_someone_else_recovers_nothing():
    from app.compilation_source_reuse import role_holder_pass

    data, audit, fields = _role_session("Direttore tecnico:", "Carla Bianchi", False)
    assert role_holder_pass(data, audit, fields, {1: PROSE, 2: TABLE}) == 0
    assert fields["n.s0"]["validation"] == "REVIEW_REQUIRED"


def test_open_user_topics_are_asked_in_form_order_grouped_by_topic():
    from app.compilation_conversation import coverage_questions

    paragraphs = [{"id": f"p{i}", "text": f"riga {i}"} for i in range(4)]
    candidates = {f"p{i}.s0": {"type": "text", "context_id": f"p{i}"} for i in range(4)}
    data = {"dialogue_coverage_revision": 1,
            "catalog": {"blocks": [{"paragraphs": paragraphs}], "candidates": candidates}}
    pool = [{"key": "decision:b", "kind": "decision", "decision_type": "designation",
             "field_ids": ["p3.s0"]},
            {"key": "decision:a", "kind": "decision", "decision_type": "attestation",
             "field_ids": ["p2.s0"]},
            {"key": "decision:c", "kind": "decision", "decision_type": "designation",
             "field_ids": ["p1.s0"]},
            {"key": "field:x", "kind": "value", "field_ids": ["p0.s0"]}]
    assert [q["key"] for q in coverage_questions(data, pool)] == ["decision:c", "decision:b"]
    data.pop("dialogue_coverage_revision")
    assert coverage_questions(data, pool) == []


def test_a_designation_keeps_only_its_own_sentences():
    reply = ("Indico Anna Riva per i rilievi. Indico anche Bruno Sala per il collaudo. "
             "Nomino Anna Riva anche coordinatrice. Confermo la dichiarazione.")
    assert designation_values(reply, ["a", "b"]) == {"a": "Anna Riva per i rilievi",
                                                     "b": "Bruno Sala per il collaudo"}


def test_a_rejected_person_fact_is_regrounded_on_the_card_of_the_role_holder():
    from app.compilation_source_reuse import role_holder_pass

    data, audit, fields = _role_session("Direttore tecnico:", "Paolo Neri", False)
    audit["facts"]["f1"].update(value="NREPLA80B12F205Z", validation="REJECTED",
                                validation_errors=["Estratto/valore non presente nella SOURCE"])
    fields["n.s0"]["validation_errors"] = ["Fatto SOURCE assente o rifiutato"]
    assert role_holder_pass(data, audit, fields, {2: TABLE}) == 1
    recovered = fields["n.s0"]
    assert recovered["proposed_value"] == "NREPLA80B12F205Z"
    assert recovered["source_evidence"][0]["quote"] in TABLE["content"]
    # The same value for someone who does not hold the role recovers nothing.
    data, audit, fields = _role_session("Direttore tecnico:", "Carla Bianchi", False)
    audit["facts"]["f1"].update(value="BNCCRL79D43L219K", validation="REJECTED")
    assert role_holder_pass(data, audit, fields, {1: PROSE, 2: TABLE}) == 0


def test_the_narrator_singular_slot_key_is_the_only_repair():
    from app.compilation_global_dialogue import singular_slots

    fixed = singular_slots('{"hold_groups": [{"proposal_slot": 4, "blocker": "source"}]}')
    assert '"proposal_slots": [4]' in fixed and "proposal_slot\"" not in fixed
    assert singular_slots("non json") == "non json"


def test_a_designation_and_its_box_confirmation_are_one_reply():
    from types import SimpleNamespace

    from app.compilation_conversation import merge_decision_assent

    replies = [SimpleNamespace(slot=1, action="VALUE"),
               SimpleNamespace(slot=1, action="CONDITION_TRUE"),
               SimpleNamespace(slot=2, action="CONDITION_TRUE")]
    compilation = {"conversation_data": {"dialogue_coverage_revision": 1}, "question": {
        "slots": [{"slot": 1, "kind": "decision", "decision_type": "designation"},
                  {"slot": 2, "kind": "applicability"}]}}
    assert [(r.slot, r.action) for r in merge_decision_assent(compilation, replies)] == [
        (1, "VALUE"), (2, "CONDITION_TRUE")]
    compilation["conversation_data"] = {}
    assert len(merge_decision_assent(compilation, replies)) == 3
