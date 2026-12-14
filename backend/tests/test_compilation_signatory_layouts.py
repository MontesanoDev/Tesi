"""Same selected person, different FORM layouts; no provider or company inference.

The person is selected by the guarded USER receipt of the FORM-owned name question, never by
a sentence of the request (ADR-21): see designate() in test_compilation_selected_person.
"""

import copy
import json
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from test_compilation_selected_person import PROFILE, designate

from app.compilation_global import build_global_input, validate_global_proposal
from app.compilation_global_sessions import initial_state
from app.compilation_signatory_form import signatory_groups
from app.compilation_source_reuse import reuse_selected_person
from app.docx_templates import inspect_docx


def prepare(doc, select=True):
    stream = BytesIO()
    doc.save(stream)
    layout = inspect_docx(stream.getvalue(), require_candidates=False)
    sources = [{"chunk_id": -7, "file_id": -3, "chunk_index": 0, "source_name": "persone.md",
        "scope": "global", "role": "source", "category": "company", "project_id": None,
        "content": PROFILE}]
    raw = {"version": 12, "fields": {}, "facts": {}, "conditions": {}, "bindings": {},
           "choice_groups": {}, "clarifications": {}, "coverage": []}
    data = initial_state(layout)
    data.update(catalog=build_global_input(layout, "alpha", sources)["form"],
        audit=validate_global_proposal(json.dumps(raw), layout, "alpha", sources),
        user_context=[{"kind": "recorded_request", "provenance": "USER", "turn_id": 18,
            "user_quote": "Preparate la domanda."}],
        dialogue={"answers": {}, "user_values": {}})
    if select and signatory_groups(data["catalog"]):
        designate(data)
    return data, layout, sources


def proposals(case):
    data, layout, sources = case
    return {f["candidate_id"]: f for f in reuse_selected_person(
        data, layout, "alpha", sources)["fields"] if f.get("source_reuse")}


def inline():
    doc = Document()
    doc.add_paragraph("Il/la sottoscritto/a ________ nato/a a ________, il ________, "
                      "C.F. ________, "
                      "residente a ________ (________) via/piazza ________ n. ________")
    return doc


def test_seven_personal_fields_recovered_from_partial_inline_grammar():
    data = prepare(inline())
    p = proposals(data)
    # The name is the USER value of the receipt, never a SOURCE proposal.
    assert {cid: f["proposed_value"] for cid, f in p.items()} == {
        "p0.s1": "Torino (TO)", "p0.s2": "12 gennaio 1985",
        "p0.s3": "NREADA85A52L219R", "p0.s4": "Milano", "p0.s5": "MI",
        "p0.s6": "Roma", "p0.s7": "24"}
    assert all(f["source_reuse"]["identity_evidence"] for f in p.values())
    assert all(f["entity"] == "person" and f["source_evidence"] for f in p.values())


def table_document(*, separate=False):
    doc = Document()
    rows = [("Il/La sottoscritto/a", ""), ("Data e luogo di nascita", ""),
            ("Codice fiscale", ""), ("Residenza", "")]
    for i, (label, _) in enumerate(rows):
        if i == 0 or separate:
            table = doc.add_table(rows=0, cols=2)
        row = table.add_row()
        row.cells[0].text = label
    return doc


@pytest.mark.parametrize("separate", [False, True])
def test_signatory_properties_can_span_label_value_rows_and_adjacent_tables(separate):
    p = proposals(prepare(table_document(separate=separate)))
    assert {f["proposed_value"] for f in p.values()} == {"NREADA85A52L219R"}
    # Compound cells are recognised, but no concatenated or half value is cited
    # as if it were literally present in a single SOURCE assertion.


def test_properties_on_continuation_paragraphs_belong_only_to_the_anchored_signatory():
    doc = Document()
    doc.add_paragraph("Il sottoscritto ________")
    doc.add_paragraph("nato a ________ il ________")
    doc.add_paragraph("C.F. ________")
    doc.add_paragraph("Direttore tecnico")
    doc.add_paragraph("Codice fiscale ________")
    p = proposals(prepare(doc))
    assert set(p) == {"p1.s0", "p1.s1", "p2.s0"}


@pytest.mark.parametrize("quote", ["Il rappresentante legale è Ada Neri.",
    "Per questa domanda il firmatario scelto è Ada Neri.", "Firmerà Ada Neri."])
def test_a_request_sentence_alone_is_never_a_selection(quote):
    data = prepare(inline(), select=False)
    data[0]["user_context"][0]["user_quote"] = quote
    assert not proposals(data)


@pytest.mark.parametrize("change", ["model_receipt", "condition_receipt", "quote_without_name",
                                    "conflict", "homonym", "general_source", "company_only",
                                    "missing_cf"])
def test_identity_and_provenance_remain_strict(change):
    data = prepare(inline())
    answer = data[0]["dialogue"]["answers"]["field:p0.s0"]
    user = data[0]["dialogue"]["user_values"]["p0.s0"]
    if change == "model_receipt":
        answer["provenance"] = "MODEL"
    elif change == "condition_receipt":
        answer["action"] = "CONDITION_TRUE"
    elif change == "quote_without_name":
        for item in (answer, user):
            item["user_quote"] = "Firma il legale rappresentante."
    elif change == "conflict":
        user["value"] = "Bea Mori"
    elif change == "homonym":
        data[2].append({**data[2][0], "chunk_id": -8, "file_id": -4,
                        "content": PROFILE.replace("85A52", "86A52")})
    elif change == "general_source":
        data[2][0]["category"] = "general"
    elif change == "company_only":
        data[2][0]["content"] = "Società Ada Neri S.r.l.; CF/PIVA IT01234567890"
    else:
        data[2][0]["content"] = PROFILE.replace("- Codice fiscale personale: NREADA85A52L219R.", "")
    assert not proposals(data)


def test_missing_personal_data_are_not_replaced_with_company_or_other_person_properties():
    data = prepare(inline())
    data[2][0]["content"] = data[2][0]["content"].replace("- Data di nascita: 12 gennaio 1985.", "")
    data[2].append({**data[2][0], "chunk_id": -8, "file_id": -4, "content":
        "Società: Alba; data costituzione: 12 gennaio 1985\n" + PROFILE.replace(
            "Ada Neri", "Bea Mori").replace("Nome: Ada", "Nome: Bea").replace(
            "Cognome: Neri", "Cognome: Mori").replace("85A52", "86A52")})
    assert "p0.s2" not in proposals(data)


def test_operator_transition_does_not_transfer_company_cf_or_address_to_signatory():
    doc = Document()
    doc.add_paragraph("Il sottoscritto ________ nato a ________ il ________ "
                      "della società ________ con codice fiscale ________ con sede in ________")
    assert set(proposals(prepare(doc))) == {"p0.s1", "p0.s2"}


def test_no_hidden_applicability_or_state_mutation():
    data = prepare(inline())
    data[0]["audit"]["fields"][0].update(conditions=["unknown"])
    data[0]["audit"]["conditions"]["unknown"] = {"result": "unknown"}
    before = copy.deepcopy(data[0])
    p = proposals(data)
    assert p and all(f["condition_checks"]["unknown"]["result"] == "unknown" for f in p.values())
    assert data[0] == before


@pytest.mark.parametrize("boundary", ["Direttore tecnico", "Società", "Un'altra persona",
                                     "Altri dati", "Se procuratore:"])
def test_owner_does_not_cross_an_unproved_heading_or_other_subject(boundary):
    doc = Document()
    doc.add_paragraph("Il sottoscritto ________")
    doc.add_paragraph(boundary)
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Codice fiscale"
    assert not proposals(prepare(doc))


def test_a_name_receipt_selects_only_its_own_signatory_block():
    doc = inline()
    doc.add_paragraph("Altra dichiarazione")
    doc.add_paragraph("Il sottoscritto ________ nato a ________ il ________")
    p = proposals(prepare(doc))
    assert p and all(cid.startswith("p0.") for cid in p)


@pytest.mark.parametrize("separate", [False, True])
def test_conditional_signatory_block_does_not_become_applicable_from_a_name(separate):
    doc = Document()
    if separate:
        doc.add_paragraph("Se procuratore:")
    doc.add_paragraph(("" if separate else "Se procuratore, ") + "il sottoscritto ________")
    doc.add_paragraph("Codice fiscale ________")
    assert not proposals(prepare(doc))


def test_explicit_skip_of_signatory_overrides_initial_selection():
    data = prepare(inline())
    data[0]["dialogue"]["answers"]["field:p0.s0"] = {
        "action": "SKIP", "provenance": "USER", "user_quote": "Lascia vuoto il firmatario"}
    assert not proposals(data)


@pytest.mark.parametrize("mutation", ["label_editable", "nested", "vertical_merge"])
def test_complex_table_is_a_boundary(mutation):
    doc = table_document()
    data, layout, sources = prepare(doc)
    table = data["catalog"]["blocks"][0]["tables"][0]
    if mutation == "label_editable":
        row = table["rows"][1]
        data["catalog"]["candidates"]["extra"] = {"context_id": row[0]["paragraph_ids"][0]}
    elif mutation == "nested":
        table["rows"][1][0]["table_ids"] = ["nested"]
    else:
        table["rows"][1][0]["vertical_merge"] = "restart"
    assert not proposals((data, layout, sources))


@pytest.mark.parametrize("slug,expected", [("trapani", 8), ("bella", 4),
    ("catanzaro", 4), ("minervino-v12-61", 9)])
def test_four_actual_forms_expose_their_signatory_block_to_the_same_generic_detector(
        slug, expected):
    """FORM side only: the person and SOURCE reuse need the USER receipt (ADR-21)."""
    fixtures = Path(__file__).parent / "fixtures"
    captured = json.loads((fixtures / "signatory-layouts-v1/cases.json").read_text())[slug]
    form_slug = "minervino" if slug == "minervino-v12-61" else slug
    layout = inspect_docx((fixtures / f"formtext-v1/{form_slug}/original.docx").read_bytes())
    raw = validate_global_proposal(json.dumps(captured["proposal"]), layout,
                                   captured["project_id"], captured["sources"])
    data = {**captured["state"], "audit": raw, "user_context": captured["user_context"]}
    [group] = signatory_groups(data["catalog"])
    assert len(group["targets"]) == expected
    data["dialogue"] = {"answers": {}, "user_values": {}}
    before = copy.deepcopy(data)
    without = reuse_selected_person(data, layout, captured["project_id"], captured["sources"])
    assert not any(f.get("source_reuse") for f in without["fields"]) and data == before


def test_incomplete_legacy_catalog_does_not_break_review_or_create_targets():
    from app.compilation_signatory_form import signatory_groups

    catalog = {"candidates": {"p0.s0": {"id": "p0.s0"}}, "blocks": [
        {"id": "paragraph:0", "paragraphs": [{"id": "paragraph:0", "text": "Dato: ______"}]}]}
    assert signatory_groups(catalog) == []


@pytest.mark.parametrize("entity,subject,value,proof", [
    ("company", "Alba S.r.l.", "01234567890", "CF della società Alba S.r.l.: 01234567890"),
    ("person", "Bea Mori", "MROBEA86A52F205L", "Firmatario: Bea Mori; CF: MROBEA86A52F205L"),
])
def test_preexisting_grounded_fact_cannot_override_selected_signatory_identity(
    entity, subject, value, proof,
):
    doc = Document()
    doc.add_paragraph("Il sottoscritto ________")
    doc.add_paragraph("Codice fiscale ________")
    data, layout, sources = prepare(doc)
    sources.append({**sources[0], "chunk_id": -8, "file_id": -4, "content": proof})
    field = next(f for f in data["audit"]["fields"] if f["candidate_id"] == "p1.s0")
    # Reproduce an independently grounded proposal; changing the selected person
    # must add a constraint even when the old fact/proof itself remains valid.
    data["audit"]["facts"]["other"] = {"entity": entity, "subject": subject,
        "property": "cf", "value": value, "validation": "GROUNDED_PROPOSAL"}
    field.update(fact_id="other", validation="GROUNDED_PROPOSAL", value=value,
        disposition="value", kind="data", form_evidence={"paragraph_id": "paragraph:1",
        "quote": "Codice fiscale"}, proposal={"fact_id": "other", "disposition": "value"},
        source_evidence=[{"chunk_id": -8, "quote": proof}])
    result = reuse_selected_person(data, layout, "alpha", sources)
    rejected = next(f for f in result["fields"] if f["candidate_id"] == "p1.s0")
    assert rejected["validation"] == "REJECTED"
    assert rejected.get("value") is None and not rejected.get("proposal_grounding")
    assert result["facts"]["other"]["validation"] == "GROUNDED_PROPOSAL"


def test_rejected_existing_subjects_update_counts_even_when_nothing_is_reused():
    doc = Document()
    doc.add_paragraph("Il sottoscritto ________")
    data, layout, sources = prepare(doc)
    data["audit"]["facts"]["other"] = {"entity": "person", "subject": "Bea Mori",
        "value": "Bea Mori", "validation": "GROUNDED_PROPOSAL"}
    data["audit"]["fields"][0].update(validation="GROUNDED_PROPOSAL", value="Bea Mori",
        fact_id="other", proposal={"fact_id": "other", "disposition": "value"})
    result = reuse_selected_person(data, layout, "alpha", sources)
    assert result["counts"] == {"REJECTED": 1}
    assert not result.get("source_reuse_count")
