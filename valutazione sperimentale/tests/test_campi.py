import json
from pathlib import Path

import pytest

from valutatore import campi
from valutatore.caso import carica

CASO = Path(__file__).resolve().parents[1] / "casi" / "minervino-v1.json"


@pytest.fixture(scope="module")
def caso():
    return carica(CASO)


@pytest.fixture(scope="module")
def gold(caso):
    return json.loads(caso.gold_json.read_text(encoding="utf-8"))


def _report(gold, allineamento, modifica=None) -> dict:
    """Report di schema 7 che scrive esattamente il gold."""
    mappa, campi_report, checkbox = allineamento["campi"], [], {}
    for campo in gold["fields"]:
        azione, valore = campo["expected"]["action"], campo["expected"].get("value")
        cid = mappa[campo["id"]]
        if azione == "write":
            campi_report.append({"cell_id": cid, "written_value": valore})
        elif azione == "write_x":
            campi_report.append({"cell_id": cid, "written_value": "X"})
        elif azione == "set_boolean" and valore:
            checkbox[cid] = True
    report = {"schema_version": 7, "fields": campi_report, "checkbox_values": checkbox}
    if modifica:
        modifica(report, mappa)
    return report


def test_allineamento_completo_e_biunivoco(caso, gold):
    a = caso.allineamento
    assert len(a["campi"]) == len(gold["fields"]) == 267
    assert len(set(a["campi"].values())) == 267
    assert not a["verifiche"]["problemi"] and not a["verifiche"]["candidati_senza_gold"]


def test_report_identico_al_gold_vale_uno(caso, gold):
    r = campi.valuta(gold, caso.allineamento, _report(gold, caso.allineamento))
    q = r["con_equivalenze"]
    assert (q["precision"], q["recall"], q["f1"]) == (1, 1, 1)
    assert q["tp"] == 64 + 6 + 3          # testi, X nelle preferenze, checkbox selezionati
    assert r["inserimenti_indebiti"] == {"scritti": 0, "su_destinazioni_da_lasciare_vuote": 194}


def test_report_vuoto_ha_recall_zero(caso, gold):
    vuoto = {"schema_version": 7, "fields": [], "checkbox_values": {}}
    q = campi.valuta(gold, caso.allineamento, vuoto)["con_equivalenze"]
    assert q["precision"] is None and q["recall"] == 0 and q["f1"] == 0
    assert q["fn"] == 73


def test_errato_conta_due_volte_e_indebito_una(caso, gold):
    def sbaglia(report, mappa):
        for campo in report["fields"]:
            if campo["cell_id"] == mappa["text.012.0"]:
                campo["written_value"] = "Marco Rossi"
        report["fields"].append({"cell_id": mappa["text.095.0"], "written_value": "Inventato"})
        report["checkbox_values"][mappa["checkbox.334433749"]] = True

    r = campi.valuta(gold, caso.allineamento, _report(gold, caso.allineamento, sbaglia))
    q = r["con_equivalenze"]
    assert (q["tp"], q["fp"], q["fn"]) == (72, 3, 1)
    assert r["esiti"]["errato"] == 1 and r["esiti"]["indebito"] == 2
    assert r["inserimenti_indebiti"]["scritti"] == 2


@pytest.mark.parametrize(("gid", "sistema", "regola"), [
    ("text.043.0", "Luca Ferri", "titolo"),
    ("text.012.3", "14 novembre 1982", "data"),
    ("text.044.0", "BA", "provincia"),
    ("text.044.0", "Bari (BA)", "provincia"),
    ("sottoscrizione.luogo_data", "Bari 15 ottobre 2026", "data+punteggiatura"),
])
def test_equivalenze_dichiarate(gold, gid, sistema, regola):
    campo = next(c for c in gold["fields"] if c["id"] == gid)
    assert campi.equivalenti(sistema, campo["expected"]["value"], campo) == regola


@pytest.mark.parametrize(("gid", "sistema"), [
    ("text.012.0", "Leonardo montemurro"),      # maiuscole: non dichiarate
    ("text.014.0", "amministratore unico e rappresentante legale"),  # ruolo diverso
    ("text.044.0", "Lecce (LE)"),               # provincia diversa
    ("text.044.0", "Bari (LE)"),                # nome e sigla incoerenti
    ("text.012.3", "15/11/1982"),               # data diversa
])
def test_nessuna_tolleranza_oltre_le_dichiarate(gold, gid, sistema):
    campo = next(c for c in gold["fields"] if c["id"] == gid)
    assert campi.equivalenti(sistema, campo["expected"]["value"], campo) is None


def test_maiuscole_contate_a_parte(caso, gold):
    def minuscole(report, mappa):
        for campo in report["fields"]:
            if campo["cell_id"] == mappa["text.012.0"]:
                campo["written_value"] = "Leonardo montemurro"

    r = campi.valuta(gold, caso.allineamento, _report(gold, caso.allineamento, minuscole))
    assert r["esiti"]["errato"] == 1 and r["errati_solo_maiuscole"] == 1


def test_segnaposto_lasciato_vale_vuoto():
    assert campi.vuoto("______") and campi.vuoto(" ….. ") and not campi.vuoto("Bari")


def test_report_vecchio_rifiutato(caso, gold):
    with pytest.raises(ValueError):
        campi.valuta(gold, caso.allineamento, {"schema_version": 3, "fields": []})
