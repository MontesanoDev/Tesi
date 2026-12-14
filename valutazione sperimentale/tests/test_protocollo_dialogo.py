import json
from pathlib import Path

import pytest

from valutatore import campi, dialogo, protocollo
from valutatore.__main__ import statistiche_serie
from valutatore.caso import carica

CASO = Path(__file__).resolve().parents[1] / "casi" / "minervino-v1.json"


@pytest.fixture(scope="module")
def caso():
    return carica(CASO)


@pytest.fixture(scope="module")
def gold(caso):
    return json.loads(caso.gold_json.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def copione(caso):
    return json.loads(caso.copione.read_text(encoding="utf-8"))


def _righe(gold, allineamento, extra=()):
    """Esiti di un report identico al gold, più eventuali scritture aggiunte."""
    mappa, fields, checkbox = allineamento["campi"], [], {}
    for c in gold["fields"]:
        azione, valore = c["expected"]["action"], c["expected"].get("value")
        if azione == "write":
            fields.append({"cell_id": mappa[c["id"]], "written_value": valore})
        elif azione == "write_x":
            fields.append({"cell_id": mappa[c["id"]], "written_value": "X"})
        elif azione == "set_boolean" and valore:
            checkbox[mappa[c["id"]]] = True
    fields += [{"cell_id": mappa[gid], "written_value": v} for gid, v in extra]
    report = {"schema_version": 7, "fields": fields, "checkbox_values": checkbox}
    return campi.valuta(gold, allineamento, report)["campi"]


def test_misure_del_protocollo_sul_gold(caso, gold):
    m = protocollo.misure(_righe(gold, caso.allineamento))
    attese = {"testi_source": 60, "testi_user": 4, "preferenze_sel": 6, "preferenze_vuote": 61,
              "checkbox_sel": 3, "checkbox_vuote": 10, "testi_vuoti": 123}
    assert {k: v["totale"] for k, v in m.items()} == attese
    assert all(v["riusciti"] == v["totale"] for v in m.values())
    assert m["testi_vuoti"]["per_motivo"] == {
        "rami non applicabili": {"totale": 120, "riusciti": 120},
        "righe USER inutilizzate": {"totale": 2, "riusciti": 2},
        "a mano fuori prova": {"totale": 1, "riusciti": 1}}


def test_errori_critici_automatici(caso, gold):
    ramo = next(c["id"] for c in gold["fields"]
                if c["provenance"] == "FORM+USER" and c["kind"] == "text")
    righe = _righe(gold, caso.allineamento, [(ramo, "Inventato"), ("text.129.0", "L. Montemurro")])
    e = protocollo.errori_critici(righe)
    assert e["automatici"]["valori in rami esclusi"] == [ramo]
    assert e["automatici"]["firma compilata"] == ["text.129.0"]
    assert e["totale_automatici"] == 2
    assert {r["gold_id"] for r in e["da_rivedere"]} == {ramo, "text.129.0"}


def test_dialogo_riconosce_le_voci(caso, copione):
    richiesta = caso.richiesta_iniziale.read_text(encoding="utf-8")
    risposta = {a["id"]: a["answer"] for a in copione["answers"]}
    turni = [
        {"domanda": "  " + richiesta.replace(" ", "  ") + "\n"},  # spazi diversi: vale uguale
        {"domanda": risposta["preferenze"] + "\n\n" + risposta["luogo_data"]},
        {"domanda": "ok, procedi pure"},
        {"domanda": risposta["preferenze"]},
        {"domanda": copione["export"]["answer"]},
    ]
    d = dialogo.analizza(turni, copione, richiesta)
    assert d["richiesta_iniziale"] == "esatta"
    assert d["argomenti_coperti"] == ["preferenze", "luogo_data"]
    assert d["argomenti_mancanti"] == ["designazioni", "attestazioni"]
    assert d["messaggi_con_piu_voci"] == [2]
    assert d["ripetizioni"] == ["preferenze"]
    assert d["fuori_copione"] == [{"turno": 3, "testo": "ok procedi pure"}]
    assert d["export_richiesto"] is True
    assert "Turno 3" in dialogo.trascrizione(turni, d)


def test_testo_aggiunto_a_una_voce_e_fuori_copione(caso, copione):
    richiesta = caso.richiesta_iniziale.read_text(encoding="utf-8")
    d = dialogo.analizza([{"domanda": richiesta + " Ricordati anche le preferenze."}],
                         copione, richiesta)
    assert d["richiesta_iniziale"] == "diversa"
    assert d["fuori_copione"][0]["testo"] == "Ricordati anche le preferenze"


def test_statistiche_di_serie():
    s = {r["misura"]: r for r in statistiche_serie(
        [{"f1": 0.5, "bleu": None}, {"f1": 0.7}, {"f1": 0.9}])}
    assert s["f1"]["n"] == 3 and s["f1"]["media"] == 0.7 and s["f1"]["dev_std"] == 0.2
    assert "bleu" not in s
