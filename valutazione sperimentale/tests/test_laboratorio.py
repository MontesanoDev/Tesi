import json
import sqlite3
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1] / "laboratorio"
sys.path.insert(0, str(LAB))

import esegui  # noqa: E402
import registra  # noqa: E402
from fotografia import senza_credenziali  # noqa: E402


def _voce(n, azione, status):
    return {"versione": n, "file": f"v{n:03d}.json.gz", "azione": azione, "status": status,
            "aggiornata": f"2026-11-11T10:{n:02d}:00+00:00"}


def test_checkpoint_dagli_eventi():
    indice = [_voce(1, "create", "DRAFT"), _voce(2, "global_analysis_start", "ANALYZING"),
              _voce(3, "global_analysis_complete", "WAITING_FOR_USER"),
              _voce(4, "global_dialogue_user_reply", "WAITING_FOR_USER"),
              _voce(5, "global_dialogue_start", "ANALYZING"),
              _voce(6, "global_dialogue_complete", "WAITING_FOR_USER"),
              _voce(8, "global_draft_generate", "GENERATED")]
    p = registra.checkpoint(indice)
    assert (p["T0"], p["T1"], p["T2"]) == ("v003.json.gz", "v006.json.gz", "v008.json.gz")
    assert p["versioni_perse"] == [7] and p["export"]
    assert p["secondi"]["analisi_iniziale"] == 120 and p["secondi"]["totale"] == 420


def test_checkpoint_senza_export_conserva_il_fallimento():
    p = registra.checkpoint([_voce(1, "create", "DRAFT"),
                             _voce(2, "global_analysis_start", "ANALYZING"),
                             _voce(3, "global_analysis_failed", "FAILED")])
    assert p["T2"] is None and not p["export"]
    assert p["T0"] == "v003.json.gz" and p["T1"] == "v003.json.gz"


def _db(cartella: Path) -> Path:
    db = sqlite3.connect(cartella / "mapi.db")
    db.executescript("""
        CREATE TABLE compilation_sessions (id TEXT, project_id TEXT, conversation_id TEXT,
            state_json TEXT, version INTEGER, updated_at TEXT);
        CREATE TABLE compilation_session_revisions (session_id TEXT, version INTEGER,
            event_json TEXT, created_at TEXT);
        CREATE TABLE conversation_turns (id INTEGER, conversation_id TEXT, question TEXT,
            answer TEXT, generation_status TEXT, model TEXT, total_tokens INTEGER,
            created_at TEXT, compilation_json TEXT);
    """)
    db.execute("INSERT INTO compilation_sessions VALUES ('s123456789', 'p1', 'c1', ?, 3, ?)",
               (json.dumps({"status": "GENERATED"}), "2026-11-11T10:03:00+00:00"))
    db.execute("INSERT INTO compilation_session_revisions VALUES ('s123456789', 3, ?, '')",
               (json.dumps({"action": "global_draft_generate"}),))
    db.execute("INSERT INTO conversation_turns VALUES (1, 'c1', 'ciao', 'ok', 'direct', 'm', "
               "10, '', ?)", (json.dumps({"session_id": "s123456789"}),))
    db.commit()
    db.close()
    return cartella


def test_registra_legge_in_sola_lettura_e_si_ferma_dopo_export(tmp_path):
    (tmp_path / "dati").mkdir()
    dati = _db(tmp_path / "dati")
    prima = (dati / "mapi.db").read_bytes()
    punti = registra.registra(dati, tmp_path / "reg", "p1", intervallo=0.01,
                              attesa_finale=0, durata_massima=5, stampa=lambda *_: None)
    assert (dati / "mapi.db").read_bytes() == prima
    assert punti["s123456789"]["T2"] == "v003.json.gz"
    salvata = registra.carica_versione(tmp_path / "reg" / "s1234567" / "v003.json.gz")
    assert salvata["stato"]["status"] == "GENERATED" and salvata["turni"][0]["domanda"] == "ciao"
    indice = json.loads((tmp_path / "reg" / "s1234567" / "checkpoint.json").read_text())
    assert indice["versioni_perse"] == [1, 2]


def test_differenze_di_configurazione_fra_run():
    base = {"laboratorio": {"commit": "a", "modifiche_non_committate": []},
            "dipendenze": {"x": 1}, "modello": {"attivo": {"modello": "m1"}},
            "caso": {"id": "c"}, "valutatore": {"codice": "v1"}}
    altro = json.loads(json.dumps(base))
    altro["valutatore"]["codice"] = "v2"
    assert esegui.differenze(base, altro) == []
    altro["modello"]["attivo"]["modello"] = "m2"
    assert esegui.differenze(base, altro) == ["modello.attivo"]


def test_indirizzo_senza_credenziali():
    assert senza_credenziali("https://utente:segreto@llm.uni.it:8443/v1?key=abc") == \
        "https://llm.uni.it:8443/v1"
