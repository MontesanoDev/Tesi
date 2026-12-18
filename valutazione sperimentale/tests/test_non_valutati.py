"""Destinazioni «not_scored» del gold: escluse da TP, FP e FN, riportate a parte.

Gold e report sintetici, costruiti qui: nessun materiale dei casi.
"""

from valutatore import bleu, campi, protocollo


def _campo(cid, azione, valore=None, tipo="text", provenienza="SOURCE"):
    return {"id": cid, "kind": tipo, "label": f"etichetta {cid}", "provenance": provenienza,
            "expected": {"action": azione, "value": valore}}


GOLD = {"fields": [
    _campo("p1.s0", "write", "Alfa Beta"),
    _campo("p1.s1", "write", "12345"),
    _campo("p2.s0", "leave_blank", None, provenienza="SOURCE_GAP"),
    _campo("p3.s0", "not_scored", None, provenienza="AMBIGUOUS"),
    _campo("p3.s1", "not_scored", None, provenienza="AMBIGUOUS"),
    _campo("p4.cb0", "set_boolean", True, tipo="checkbox", provenienza="USER"),
]}
ALLINEAMENTO = {"campi": {f["id"]: f["id"] for f in GOLD["fields"]},
                "checkbox_iniziali": {"p4.cb0": False}}


def _report(testi: dict, checkbox: dict | None = None) -> dict:
    return {"schema_version": 7,
            "fields": [{"cell_id": k, "written_value": v} for k, v in testi.items()],
            "checkbox_values": checkbox or {}}


def test_a_written_not_scored_destination_counts_nowhere():
    report = _report({"p1.s0": "Alfa Beta", "p1.s1": "99999", "p3.s0": "Gamma Delta"},
                     {"p4.cb0": True})
    esito = campi.valuta(GOLD, ALLINEAMENTO, report)
    # corretti: p1.s0 e la casella; errato: p1.s1 (FP + FN). p3.s0 scritto non conta.
    assert {k: esito["con_equivalenze"][k] for k in ("tp", "fp", "fn")} == \
        {"tp": 2, "fp": 1, "fn": 1}
    assert esito["esiti"]["non_valutato"] == 2
    assert esito["inserimenti_indebiti"] == {"scritti": 0, "su_destinazioni_da_lasciare_vuote": 1}
    assert esito["non_valutati"] == [
        {"gold_id": "p3.s0", "catalogo": "p3.s0", "etichetta": "etichetta p3.s0",
         "sistema": "Gamma Delta", "scritto": True},
        {"gold_id": "p3.s1", "catalogo": "p3.s1", "etichetta": "etichetta p3.s1",
         "sistema": None, "scritto": False}]


def test_an_empty_not_scored_destination_is_not_a_missing_value():
    esito = campi.valuta(GOLD, ALLINEAMENTO, _report({"p1.s0": "Alfa Beta", "p1.s1": "12345"},
                                                     {"p4.cb0": True}))
    assert esito["con_equivalenze"]["fn"] == 0
    assert esito["con_equivalenze"]["f1"] == 1.0
    assert esito["esiti"]["mancante"] == 0


def test_protocol_measures_and_field_bleu_ignore_not_scored_destinations():
    righe = campi.valuta(GOLD, ALLINEAMENTO, _report(
        {"p1.s0": "Alfa Beta", "p1.s1": "12345", "p3.s0": "Gamma Delta"}))["campi"]
    misure = protocollo.misure(righe)
    assert misure["testi_vuoti"]["totale"] == 1
    assert protocollo.vuoti(righe)["totale"] == 1
    punteggio = bleu.campi(righe)
    assert punteggio["campi_sistema"] == 2
    assert punteggio["bleu"] == 100.0


def test_a_gold_without_values_has_no_f1_until_something_is_written():
    gold = {"fields": [_campo("p1.s0", "leave_blank", None, provenienza="SOURCE_GAP"),
                       _campo("p1.s1", "leave_blank", None, provenienza="SOURCE_GAP")]}
    allineamento = {"campi": {"p1.s0": "p1.s0", "p1.s1": "p1.s1"}, "checkbox_iniziali": {}}
    vuoto = campi.valuta(gold, allineamento, _report({}))
    assert vuoto["con_equivalenze"]["f1"] is None
    assert protocollo.vuoti(vuoto["campi"])["rispettati"] == 2
    scritto = campi.valuta(gold, allineamento, _report({"p1.s1": "valore"}))
    assert protocollo.vuoti(scritto["campi"])["indebiti"] == 1
