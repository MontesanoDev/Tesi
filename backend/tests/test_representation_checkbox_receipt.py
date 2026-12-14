"""A representation receipt never marks its box by itself (ADR-21); the choice is asked."""


import pytest
from docx import Document
from test_compilation_catalog import encoded, native_checkbox

from app import compilation_branch_evidence as branches
from app import compilation_scope_review as scope
from app.compilation_choices import materialize_choices
from app.compilation_global import build_global_input, validate_global_proposal
from app.docx_templates import inspect_docx

LABEL = 'Legale rappresentante di società di ingegneria'
CID = 'p3.cb0'


def case(tail=' avente la seguente'):
    import json

    doc = Document()
    doc.add_paragraph('IN QUALITÀ DI')
    for option, text in [('Professionista singolo', 'Recapito: ________'),
                         (LABEL + tail, 'Denominazione: ________'),
                         ('Mandatario di raggruppamento', None)]:
        p = doc.add_paragraph()
        native_checkbox(p, legacy=False, checked=False)
        p.add_run(' ' + option)
        if text:
            doc.add_paragraph(text)
    doc.add_paragraph('CHIEDE')
    layout = inspect_docx(encoded(doc))
    catalog = build_global_input(layout, 'alpha', [])['form']
    payload = {'version': 12, 'facts': {}, 'fields': {}, 'bindings': {}, 'coverage': [],
        'clarifications': {}, 'choice_groups': {}, 'conditions': {'company': {
            'form': {'paragraph_id': 'paragraph:3', 'quote': LABEL},
            'aspect': 'representation', 'operator': 'semantic', 'fact_ids': [],
            'reason': 'Qualità del dichiarante', 'scope': [
                {'kind': 'candidate', 'id': c} for c in [CID, 'p4.s0']]}}}
    audit = validate_global_proposal(json.dumps(payload), layout, 'alpha', [])
    field = next(f for f in audit['fields'] if f['candidate_id'] == 'p4.s0')
    field.update(label='Denominazione', form_evidence={
        'paragraph_id': 'paragraph:4', 'quote': 'Denominazione: ________'})
    data = {'generation_revision': 3, 'catalog': catalog, 'audit': audit,
            'writable_ids': list(catalog['candidates']), 'dialogue': {
                'answers': {}, 'user_values': {}}}
    receipt = {'provenance': 'USER', 'action': 'CONDITION_TRUE', 'applies': True,
        'ambiguity_check': 'SEMANTIC_GUARD', 'question': 'Confermi questa qualità: ' + LABEL + '?',
        'user_quote': 'Confermo: società di ingegneria tramite il suo legale rappresentante.',
        'affected_fields': ['p4.s0']}
    data['dialogue']['answers']['condition:company'] = receipt
    sign(data)
    return data, layout


def sign(data):
    r = data['dialogue']['answers']['condition:company']
    r['scope_validation'] = scope.proof(scope.target(data, 'condition:company',
                                                    r['affected_fields']), r)


def derive(data, layout):
    return {**data, 'audit': branches.reconcile_branches(data, layout, 'alpha', [])}


def test_a_representation_receipt_opens_the_explicit_choice_and_marks_nothing():
    data, layout = case()
    derived = derive(data, layout)
    assert "receipt_choice_values" not in derived["audit"]
    assert branches.effective_user_values(derived) == {}
    group = derived["audit"]["choice_groups"]["form_capacity_0"]
    assert group["origin"] == "FORM_capacity_choice" and CID in group["applicable"]
    with pytest.raises((ValueError, KeyError)):
        materialize_choices(derived, [], [CID])
