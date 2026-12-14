"""Literal FORM branch, registered participation and named SOURCE role stay separate."""

import copy
import json

import pytest
from docx import Document
from test_compilation_catalog import encoded, native_checkbox

from app.compilation_global import build_global_input, validate_global_proposal


def case():
    doc = Document()
    doc.add_paragraph("IN QUALITÀ DI")
    p = doc.add_paragraph()
    native_checkbox(p)
    p.add_run(" Professionista singolo")
    doc.add_paragraph("Recapito: ________")
    p = doc.add_paragraph()
    native_checkbox(p)
    p.add_run(" Legale rappresentante di società di ingegneria")
    doc.add_paragraph("Denominazione: ________")
    doc.add_paragraph(
        "la quale ha come Responsabile Tecnico (per le società di ingegneria) "
        "o Responsabile Progettazione (per le società di professionisti):"
    )
    doc.add_paragraph("Nome e cognome: ________")
    doc.add_paragraph("C.F.: ________")
    p = doc.add_paragraph()
    native_checkbox(p)
    p.add_run(" Mandatario di raggruppamento")
    doc.add_paragraph("CHIEDE")
    from app.docx_templates import inspect_docx

    layout = inspect_docx(encoded(doc))
    sources = [
        dict(
            chunk_id=-1,
            file_id=-1,
            chunk_index=0,
            source_name="azienda.md",
            role="source",
            scope="global",
            project_id=None,
            category="company",
            content="Denominazione: Vega S.r.l.\nTipologia: società di ingegneria",
        ),
        dict(
            chunk_id=-2,
            file_id=-2,
            chunk_index=0,
            source_name="persone.md",
            role="source",
            scope="global",
            project_id=None,
            category="company",
            content="- **Nora Serra:** Responsabile Tecnico di Vega S.r.l.; C.F. SRRNRO85A41F205D.",
        ),
    ]
    catalog = build_global_input(layout, "alpha", sources)["form"]
    ps = {p["id"]: p for b in catalog["blocks"] for p in b["paragraphs"]}
    form = {"paragraph_id": "paragraph:5", "quote": ps["paragraph:5"]["text"]}
    payload = {
        "version": 12,
        "coverage": [],
        "uncertain_paragraph_ids": [],
        "choice_groups": {},
        "clarifications": {},
        "conditions": {
            "company": {
                "form": {"paragraph_id": "paragraph:3", "quote": ps["paragraph:3"]["text"]},
                "aspect": "participation",
                "operator": "semantic",
                "fact_ids": [],
                "reason": "Qualità della domanda",
                "scope": [
                    {"kind": "candidate", "id": c} for c in ["p3.cb0", "p4.s0", "p6.s0", "p7.s0"]
                ],
            },
            "technical": {
                "form": form,
                "aspect": "professional",
                "operator": "semantic",
                "fact_ids": ["type", "role"],
                "reason": "Responsabile aziendale",
                "scope": [{"kind": "candidate", "id": c} for c in ["p6.s0", "p7.s0"]],
            },
        },
        "bindings": {
            "person": {
                "form": form,
                "required_role": "Responsabile Tecnico",
                "source_role": "Responsabile Tecnico",
                "evidence": [{"chunk_id": -2, "quote": sources[1]["content"]}],
            }
        },
        "facts": {},
        "fields": {},
    }
    for fid, entity, aspect, subject, prop, value, chunk, quote in [
        (
            "company",
            "company",
            "legal_type",
            "Vega S.r.l.",
            "denominazione",
            "Vega S.r.l.",
            -1,
            "Denominazione: Vega S.r.l.",
        ),
        (
            "type",
            "company",
            "legal_type",
            "Vega S.r.l.",
            "tipologia",
            "società di ingegneria",
            -1,
            "Tipologia: società di ingegneria",
        ),
        (
            "role",
            "person",
            "professional",
            "Nora Serra",
            "ruolo",
            "Responsabile Tecnico",
            -2,
            sources[1]["content"],
        ),
        (
            "name",
            "person",
            "identity",
            "Nora Serra",
            "nome",
            "Nora Serra",
            -2,
            sources[1]["content"],
        ),
        (
            "cf",
            "person",
            "identity",
            "Nora Serra",
            "codice_fiscale",
            "SRRNRO85A41F205D",
            -2,
            sources[1]["content"],
        ),
    ]:
        payload["facts"][fid] = dict(
            entity=entity,
            aspect=aspect,
            subject=subject,
            property=prop,
            value=value,
            evidence=[dict(chunk_id=chunk, quote=quote)],
        )
    for cid, fid, conditions in [
        ("p4.s0", "company", ["company"]),
        ("p6.s0", "name", ["company", "technical"]),
        ("p7.s0", "cf", ["company", "technical"]),
    ]:
        payload["fields"][cid] = dict(
            label=payload["facts"][fid]["property"],
            kind="data",
            disposition="conditional",
            reason="Applicabilità del ramo da verificare",
            property=payload["facts"][fid]["property"],
            fact_id=fid,
            conditions=conditions,
            form={
                "paragraph_id": catalog["candidates"][cid]["context_id"],
                "quote": ps[catalog["candidates"][cid]["context_id"]]["text_with_fields"],
            },
            **({"binding_id": "person"} if fid != "company" else {}),
        )
    audit = validate_global_proposal(
        json.dumps(payload), layout, "alpha", sources, expected_version=12
    )
    assert all(
        f.get("proposal_grounding") == "GROUNDED_PROPOSAL"
        for f in audit["fields"]
        if f["candidate_id"] in payload["fields"]
    )
    receipt = {
        "provenance": "USER",
        "action": "CONDITION_TRUE",
        "applies": True,
        "question": "Confermi la qualità di legale rappresentante di società di ingegneria?",
        "user_quote": "Vega S.r.l. partecipa soltanto come società di ingegneria.",
    }
    data = {
        "catalog": catalog,
        "audit": audit,
        "writable_ids": list(catalog["candidates"]),
        "dialogue": {
            "answers": {
                "condition:company": receipt,
                "condition:technical": {
                    "provenance": "USER",
                    "action": "SKIP",
                    "user_quote": "Non fornisco una conferma aggiuntiva sul ruolo tecnico.",
                },
            },
            "user_values": {},
        },
    }
    return data, layout, sources


def reconciled(data, layout, sources):
    from app.compilation_branch_evidence import reconcile_branches

    return reconcile_branches(data, layout, "alpha", sources)


def test_a_branch_is_never_proved_by_combining_receipt_form_and_source():
    """ADR-21: the composed FORM/USER/SOURCE proof of a branch was removed. The dependent
    condition stays open even when the request, the FORM and a SOURCE role agree."""
    data, layout, sources = case()
    before = copy.deepcopy(data)
    result = reconciled(data, layout, sources)
    assert data == before
    condition = result["conditions"]["technical"]
    assert condition["result"] == "unknown" and "branch_evidence" not in condition
    for field in result["fields"]:
        if field["candidate_id"] in {"p6.s0", "p7.s0"}:
            assert field["condition_checks"]["technical"]["result"] == "unknown"


def test_a_condition_receipt_alone_never_marks_a_box():
    """ADR-21: no box is derived from a condition receipt; only an explicit choice marks it."""
    data, layout, sources = case()
    data["audit"] = reconciled(data, layout, sources)
    from app.compilation_branch_evidence import effective_user_values
    from app.compilation_choices import materialize_choices

    assert "receipt_choice_values" not in data["audit"]
    assert effective_user_values(data) == data["dialogue"]["user_values"]
    with pytest.raises((ValueError, KeyError)):
        materialize_choices(data, [], ["p3.cb0"])


def test_stale_or_tampered_derived_checkbox_cannot_pass_export():
    data, layout, sources = case()
    data["audit"] = reconciled(data, layout, sources)
    from app.compilation_branch_evidence import effective_user_values
    from app.compilation_choices import materialize_choices

    data["dialogue"]["answers"]["condition:company"]["applies"] = False
    assert "p3.cb0" not in effective_user_values(data)
    with pytest.raises((ValueError, KeyError)):
        materialize_choices(data, [], ["p3.cb0"])
