"""Correzioni metodologiche dell'11 dicembre 2026: BLEU sui campi, vuoti per provenienza,
riga DRAFT_NOTICE, versione delle equivalenze ed errata V1.1."""

import json
import sys
from pathlib import Path

import pytest

from valutatore import bleu, protocollo
from valutatore.caso import CasoNonValido, carica_equivalenze, sha256
from valutatore.sezioni import DRAFT_NOTICE, confronta

CARTELLA = Path(__file__).resolve().parents[1]


def _riga(gold_id, atteso, sistema, esito, tipo="testo", provenienza="SOURCE"):
    return {"gold_id": gold_id, "tipo": tipo, "provenienza": provenienza,
            "atteso": atteso, "sistema": sistema, "esito": esito}


def test_bleu_campi_ordine_naturale_e_pavimento_zero():
    righe = [_riga("p2.s10", "Bari", "Bari", "corretto"),
             _riga("p2.s9", "Mario Rossi", None, "mancante"),
             _riga("p1.cb0", True, True, "corretto", tipo="checkbox")]
    vuoto = bleu.campi([{**r, "sistema": None} for r in righe])
    assert vuoto["bleu"] == 0 and vuoto["chrf"] == 0
    identico = bleu.campi([{**r, "sistema": r["atteso"]} for r in righe])
    assert identico["bleu"] == 100 and identico["campi_gold"] == 2
    # L'ordine è quello naturale degli ID: p2.s9 prima di p2.s10.
    invertito = bleu.campi([_riga("p2.s9", "Mario Rossi", "Bari", "errato"),
                            _riga("p2.s10", "Bari", "Mario Rossi", "errato")])
    assert invertito["bleu"] < 100


def test_bleu_campi_conta_gli_indebiti_e_ignora_gold_senza_testi():
    righe = [_riga("p1.s0", "Bari", "Bari", "corretto"),
             _riga("p1.s1", None, "Valore inventato", "indebito", provenienza="SOURCE_GAP")]
    assert bleu.campi(righe)["bleu"] < 100
    assert bleu.campi([_riga("p1.s1", None, None, "vuoto_corretto")])["bleu"] is None


def test_vuoti_e_indebiti_per_provenienza():
    righe = [_riga("a", None, None, "vuoto_corretto", provenienza="SOURCE_GAP"),
             _riga("b", None, "x", "indebito", provenienza="FORM+USER"),
             _riga("c", False, True, "indebito", tipo="checkbox",
                   provenienza="USER_GROUP_EFFECT"),
             _riga("d", None, None, "vuoto_corretto", provenienza="USER"),
             _riga("e", "Bari", "Bari", "corretto")]
    v = protocollo.vuoti(righe)
    assert (v["totale"], v["rispettati"], v["indebiti"]) == (4, 2, 2)
    per = v["per_provenienza"]
    assert per["form_user"] == {"totale": 1, "rispettati": 0, "indebiti": 1}
    assert per["user_group_effect"]["indebiti"] == 1
    assert per["altre"] == {"totale": 1, "rispettati": 1, "indebiti": 0}
    assert per["no_decision"]["totale"] == 0


def test_la_riga_draft_notice_non_entra_nel_bleu():
    originale = ["Il sottoscritto ____", "Data ____"]
    generato = [DRAFT_NOTICE, "Il sottoscritto Mario Rossi", "Data ____"]
    c = confronta(originale, ["Il sottoscritto Mario Rossi", "Data ____"], generato)
    assert c.note["marcatori_tolti"]["generato"] == [DRAFT_NOTICE]
    assert c.generato[0] == c.manuale[0] and c.fuori_gold == []


def test_versione_delle_equivalenze(tmp_path):
    vecchio = tmp_path / "v1.json"
    vecchio.write_text(json.dumps({"gold_json_sha256": "abc", "campi": {}}), encoding="utf-8")
    assert carica_equivalenze(vecchio, "abc")["versione"] == "V1"
    with pytest.raises(CasoNonValido):
        carica_equivalenze(vecchio, "altro")


def test_errata_v11_tocca_solo_i_campi_elencati():
    sys.path.insert(0, str(CARTELLA / "laboratorio"))
    from errata_v11 import QUALITA, TUTTI, errata

    from valutatore.campi import equivalenti

    for caso in TUTTI:
        dati = errata(caso)
        assert dati["versione"] == "V1.1"
        assert dati["gold_json_sha256"] == sha256(
            CARTELLA / "gold-benchmark" / caso / "gold.json")
        v1 = CARTELLA / "casi" / f"{caso}-equivalenze-v1.json"
        prima = json.loads(v1.read_text(encoding="utf-8"))["campi"] if v1.is_file() else {}
        cambiati = {k for k, v in dati["campi"].items()
                    if {x: y for x, y in v.items() if x != "errata_v1_1"} != prima.get(k)}
        attesi = {"craa-v1": {"p13.s0"}, "bella-v1": {"p21.s3", "p21.s5"},
                  "cesano-v1": set(), "trapani-v1": set(),
                  "catanzaro-v1": {"t0.r7.c1", "t25.r4.c3", "t0.r3.c1", "t41.r1.c4"}}[caso]
        assert cambiati == attesi, caso
    regole = errata("bella-v1")["campi"]
    campo = {"label": "x", "provenance": "SOURCE", "kind": "text",
             "equivalences": {"dichiarate": regole["p21.s3"]}}
    assert all(equivalenti(f, "rappresentante legale", campo) for f in QUALITA)
    assert equivalenti("Rappresentante legale", "rappresentante legale", campo) is None
    sede = {**campo, "equivalences": {"dichiarate": regole["p21.s5"]}}
    atteso = "Via Giovanni Amendola 172/C, 70126 Bari (BA)"
    assert equivalenti(atteso + ", Italia", atteso, sede)
    assert equivalenti("Via Amedeo 24, 70126 Bari (BA), Italia", atteso, sede) is None
