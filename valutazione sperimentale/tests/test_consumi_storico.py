import csv
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "laboratorio"))

import pytest  # noqa: E402
import storico  # noqa: E402

from valutatore.consumi import _usage_nel_testo, consumi, normalizza  # noqa: E402

SID = "abcdef0123456789"


def test_normalizza_i_formati_dei_provider():
    deepseek = normalizza({"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120,
                           "prompt_tokens_details": {"cached_tokens": 64},
                           "completion_tokens_details": {"reasoning_tokens": 5}})
    assert deepseek == {"totale": 120, "input": 100, "cache": 64, "output": 20,
                        "ragionamento": 5}
    claude = normalizza({"input_tokens": 10, "output_tokens": 7, "cache_read_input_tokens": 90,
                         "cache_creation_input_tokens": 0})
    assert (claude["input"], claude["cache"], claude["totale"]) == (100, 90, 107)
    gemini = normalizza({"promptTokenCount": 50, "candidatesTokenCount": 9,
                         "thoughtsTokenCount": 3, "totalTokenCount": 62})
    assert (gemini["output"], gemini["ragionamento"], gemini["totale"]) == (12, 3, 62)
    assert normalizza({}) is None and normalizza(None) is None


def test_usage_da_un_flusso_di_eventi():
    flusso = ('data: {"choices": []}\n\ndata: {"choices": [], "usage": '
              '{"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}}\n\n'
              'data: [DONE]\n')
    assert _usage_nel_testo(flusso)["totale"] == 7


def _scrivi(percorso: Path, dati) -> None:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(dati if isinstance(dati, str) else json.dumps(dati), encoding="utf-8")


def _usage(totale: int) -> dict:
    return {"prompt_tokens": totale - 10, "completion_tokens": 10, "total_tokens": totale}


def _laboratorio(cartella: Path, *, extra: bool = False) -> Path:
    radice = cartella / "uploads" / "progetto" / "_global_compilations" / SID
    analisi = radice / "a1"
    _scrivi(analisi / "segments" / "1" / "http-response-1.txt", {"usage": _usage(1000)})
    _scrivi(analisi / "segments" / "2" / "http-response-1.txt", {"usage": _usage(500)})
    _scrivi(analisi / "segments" / "report.json", {"usage": _usage(1500)})  # aggregato
    _scrivi(analisi / "metrics.json", {"usage": _usage(1500)})  # aggregato
    _scrivi(analisi / "initial-decisions" / "result.json", {"usage": _usage(40)})
    _scrivi(analisi / "dialogue" / "d1" / "http-response.txt", {"usage": _usage(300)})
    _scrivi(analisi / "dialogue" / "d1" / "result.json", {"usage": _usage(300)})  # copia
    _scrivi(analisi / "dialogue" / "recovery-1.json", {"usage": _usage(300)})  # copia
    _scrivi(analisi / "routing" / "r1" / "trace.json",
            {"seconds": 3.0, "attempts": [{"usage": _usage(80)}]})  # token già nel turno
    _scrivi(radice / "segment-cache" / "x.json", {"usage": _usage(999)})
    if extra:
        _scrivi(analisi / "nuova-chiamata" / "esito.json", {"usage": _usage(70)})
    db = sqlite3.connect(cartella / "mapi.db")
    db.executescript("""
        CREATE TABLE compilation_sessions (id TEXT, state_json TEXT, conversation_id TEXT);
        CREATE TABLE compilation_session_revisions (session_id TEXT, version INTEGER,
            event_json TEXT, created_at TEXT);
        CREATE TABLE conversation_turns (id INTEGER, conversation_id TEXT, total_tokens INTEGER,
            generation_status TEXT, compilation_json TEXT);
    """)
    stato = {"global_compilation": {
        "artifact_path": f"progetto/_global_compilations/{SID}/a1", "provider": "deepseek",
        "model": "deepseek-flash", "compilation_profile": "sezioni", "usage": _usage(1500)}}
    db.execute("INSERT INTO compilation_sessions VALUES (?, ?, 'c1')", (SID, json.dumps(stato)))
    for versione, azione, minuti in ((1, "create", "00:00"), (2, "global_analysis_start", "00:00"),
                                     (3, "global_analysis_complete", "02:00"),
                                     (4, "global_dialogue_user_reply", "03:00"),
                                     (5, "global_dialogue_start", "03:00"),
                                     (6, "global_dialogue_complete", "03:10"),
                                     (7, "global_draft_generate", "05:00")):
        db.execute("INSERT INTO compilation_session_revisions VALUES (?, ?, ?, ?)",
                   (SID, versione, json.dumps({"action": azione}),
                    f"2026-11-12T10:{minuti}+00:00"))
    for i, (token, sessione) in enumerate(((100, SID), (200, None), (999, "altra"))):
        db.execute("INSERT INTO conversation_turns VALUES (?, 'c1', ?, 'direct', ?)",
                   (i, token, json.dumps({"session_id": sessione} if sessione else {})))
    db.commit()
    db.close()
    return cartella


def test_consumi_contano_ogni_chiamata_una_volta(tmp_path):
    c = consumi(_laboratorio(tmp_path), SID[:8])
    assert c["token"] | {"dettaglio_analisi_dialogo": None} == {
        "totale": 1840 + 300, "analisi": 1540, "dialogo": 300, "chat": 300,
        "dettaglio_analisi_dialogo": None, "completi": True}
    assert c["token"]["dettaglio_analisi_dialogo"]["output"] == 40
    assert c["chiamate"] == {"analisi": 3, "dialogo": 1, "turni_chat": 2}
    assert c["secondi"] == {"totale": 300.0, "analisi": 120.0, "dialogo_ai": 10.0,
                            "chat_ai": 3.0, "ai": 133.0, "operatore": 167.0}
    assert c["export"] and c["modello"]["nome"] == "deepseek-flash"


def test_consumi_segnalano_file_sconosciuti(tmp_path):
    c = consumi(_laboratorio(tmp_path, extra=True), SID)
    assert not c["token"]["completi"]
    assert c["file_non_contati"] == ["a1/nuova-chiamata/esito.json"]


def test_storico_aggiunge_senza_ripetere_e_conserva_le_righe(tmp_path):
    percorso = tmp_path / "storico.csv"
    with percorso.open("w", newline="", encoding="utf-8") as uscita:  # storico di una versione
        scrittore = csv.DictWriter(uscita, fieldnames=["inizio", "serie", "sessione"])
        scrittore.writeheader()
        scrittore.writerow({"inizio": "2026-11-01", "serie": "vecchia", "sessione": "s0"})
    consumo = consumi(_laboratorio(tmp_path), SID)
    valutazione = {"f1": "0.8", "testi_source_riusciti": "50", "testi_source_totale": "60",
                   "testi_vuoti_riusciti": "120", "testi_vuoti_totale": "123",
                   "checkbox_vuote_riusciti": "10", "checkbox_vuote_totale": "10"}
    fotografia = {"laboratorio": {"commit": "fb46a62" + "0" * 33, "descrizione": "r3.1"}}
    voce = storico.riga(serie="baseline", run=1, nota="prima", consumo=consumo,
                        valutazione=valutazione, fotografia=fotografia, caso="minervino-v1",
                        ambiente=None, cartella=None)
    assert storico.aggiungi([voce], percorso) == []
    assert storico.aggiungi([voce], percorso) == [SID]
    colonne, righe = storico.leggi(percorso)
    assert colonne == list(storico.COLONNE)  # intestazione vecchia riordinata e completata
    assert [r["sessione"] for r in righe] == ["s0", SID]
    nuova = righe[1]
    assert (nuova["esito"], nuova["commit"], nuova["versione_app"]) == \
        ("esportata", "fb46a6200000", "r3.1")
    assert (nuova["testi_source"], nuova["vuoti"], nuova["vuoti_tot"]) == ("50", "130", "133")
    assert (nuova["token_totali"], nuova["secondi_operatore"]) == ("2140", "167.0")


def test_etichette_validate_e_normalizzate():
    assert storico.etichette(["Campi per chiamata=100", "prompt=v2"]) == \
        {"campi_per_chiamata": "100", "prompt": "v2"}
    with pytest.raises(storico.EtichettaNonValida):
        storico.etichette(["senza-uguale"])


def _voce(consumo, serie, sessione, f1, campi=None, esito=True):
    voce = storico.riga(serie=serie, run=1, nota="", consumo=consumo | {
        "sessione": sessione, "export": esito}, valutazione={"f1": f1}, fotografia={},
        caso="minervino-v1", ambiente=None, cartella=None,
        etichette={"campi_per_chiamata": campi} if campi else None)
    return voce


def test_etichette_parametri_misurati_e_confronto(tmp_path):
    percorso = tmp_path / "storico.csv"
    consumo = consumi(_laboratorio(tmp_path), SID)
    storico.aggiungi([_voce(consumo, "r31", "s1", "0.70")], percorso)  # prima delle etichette
    storico.aggiungi([_voce(consumo, "r31-100", "s2", "0.80", "100"),
                      _voce(consumo, "r31-100", "s3", "0.90", "100"),
                      _voce(consumo, "r31-100", "s4", "", "100", esito=False)], percorso)
    colonne, righe = storico.leggi(percorso)
    assert colonne.index("et_campi_per_chiamata") == colonne.index("nota") + 1
    assert righe[0]["et_campi_per_chiamata"] == "" and righe[0]["f1"] == "0.70"
    assert righe[1]["thinking"] == "" and righe[1]["segmenti"] == ""  # niente request.json

    # etichetta aggiunta dopo alla serie vecchia: le misure non cambiano
    assert storico.etichetta({"serie": "r31"}, {"campi_per_chiamata": "60"}, percorso) == 1
    _, righe = storico.leggi(percorso)
    assert righe[0]["et_campi_per_chiamata"] == "60" and righe[0]["f1"] == "0.70"

    gruppi = storico.confronta("et_campi_per_chiamata", righe)
    assert [(g["et_campi_per_chiamata"], g["run"], g["falliti"], g["f1"]) for g in gruppi] == \
        [("60", 1, 0, 0.7), ("100", 3, 1, 0.85)]
    assert gruppi[1]["f1_dev"] == 0.071


def test_parametri_dalla_richiesta_dei_segmenti(tmp_path):
    from valutatore.consumi import parametri
    analisi = tmp_path / "a1"
    _scrivi(analisi / "segments" / "report.json", {"segments": [
        {"candidate_count": 100}, {"candidate_count": 67}]})
    _scrivi(analisi / "segments" / "1" / "request.json", {
        "temperature": 0.1, "max_tokens": 49152, "thinking": {"type": "enabled"},
        "reasoning_effort": "low"})
    assert parametri(analisi) == {
        "segmenti": 2, "campi_per_segmento": [100, 67], "campi_per_segmento_max": 100,
        "temperatura": 0.1, "max_tokens": 49152, "thinking": "enabled",
        "reasoning_effort": "low"}
