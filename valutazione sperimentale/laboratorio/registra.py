"""Registra lo stato delle sessioni di compilazione mentre un'esecuzione è in corso.

Nel database l'app conserva solo lo stato corrente della sessione e, per ogni
versione, l'evento che l'ha prodotta: lo stato a metà dialogo si perde alla
versione successiva. Il protocollo chiede invece tre checkpoint:

- T0: dopo la sola richiesta iniziale, prima di qualunque risposta;
- T1: dopo le risposte effettive, prima dell'export;
- T2: l'export.

Il registratore legge il database del laboratorio in sola lettura, a intervalli
brevi, e salva ogni nuova versione dello stato (compressa) con il suo evento e
i turni della chat. Alla fine individua i checkpoint dagli eventi e li scrive in
checkpoint.json. Non scrive nulla nell'app.

Di solito lo avvia laboratorio/esegui.py. Da solo:

    uv run python laboratorio/registra.py --progetto <id progetto> --uscita <cartella>
"""

import argparse
import gzip
import json
import sqlite3
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

DATI_LAB = Path("/home/montesano/tesi-valutazione-20261111/backend/data")
ANALISI_FINITA = "global_analysis_complete"
RISPOSTA_UTENTE = "global_dialogue_user_reply"
EXPORT = "global_draft_generate"
IN_CORSO = {"ANALYZING"}


def _connetti(dati: Path) -> sqlite3.Connection:
    # Connessione breve e in sola lettura: il DB usa il journal classico, quindi una
    # lettura lunga bloccherebbe le scritture del backend.
    return sqlite3.connect(f"file:{dati / 'mapi.db'}?mode=ro", uri=True, timeout=5)


def _riprova(funzione: Callable, tentativi: int = 5):
    for prova in range(tentativi):
        try:
            return funzione()
        except sqlite3.OperationalError:
            if prova == tentativi - 1:
                raise
            time.sleep(0.2 * (prova + 1))
    return None


def versioni_correnti(dati: Path, progetto: str) -> dict[str, int]:
    def leggi():
        with _connetti(dati) as db:
            return dict(db.execute("SELECT id, version FROM compilation_sessions "
                                   "WHERE project_id = ?", (progetto,)).fetchall())
    return _riprova(leggi)


def leggi_versione(dati: Path, sessione: str) -> dict:
    def leggi():
        with _connetti(dati) as db:
            riga = db.execute("SELECT version, state_json, conversation_id, updated_at "
                              "FROM compilation_sessions WHERE id = ?", (sessione,)).fetchone()
            evento = db.execute("SELECT event_json, created_at FROM compilation_session_revisions"
                                " WHERE session_id = ? AND version = ?",
                                (sessione, riga[0])).fetchone()
            turni = db.execute(
                "SELECT id, question, answer, generation_status, model, total_tokens, "
                "created_at, compilation_json FROM conversation_turns "
                "WHERE conversation_id = ? ORDER BY id", (riga[2],)).fetchall()
        return riga, evento, turni
    riga, evento, turni = _riprova(leggi)
    return {
        "sessione": sessione, "versione": riga[0], "aggiornata": riga[3],
        "registrata": datetime.now().astimezone().isoformat(timespec="seconds"),
        "evento": json.loads(evento[0]) if evento else None,
        "stato": json.loads(riga[1]),
        "turni": [{"id": t[0], "domanda": t[1], "risposta": t[2], "esito": t[3],
                   "modello": t[4], "token": t[5], "creato": t[6],
                   "compilazione": json.loads(t[7]) if t[7] else None} for t in turni],
    }


def salva(cartella: Path, versione: dict) -> dict:
    """Salva la versione e ne restituisce il sommario per l'indice."""
    destinazione = cartella / versione["sessione"][:8]
    destinazione.mkdir(parents=True, exist_ok=True)
    nome = f"v{versione['versione']:03d}.json.gz"
    with gzip.open(destinazione / nome, "wt", encoding="utf-8") as uscita:
        json.dump(versione, uscita, ensure_ascii=False)
    (destinazione / "turni.json").write_text(
        json.dumps(versione["turni"], ensure_ascii=False, indent=2), encoding="utf-8")
    return {"versione": versione["versione"], "file": nome,
            "azione": (versione["evento"] or {}).get("action"),
            "status": versione["stato"].get("status"), "aggiornata": versione["aggiornata"],
            "registrata": versione["registrata"], "turni": len(versione["turni"])}


def _secondi(da: dict | None, a: dict | None) -> float | None:
    try:
        return round((datetime.fromisoformat(a["aggiornata"])
                      - datetime.fromisoformat(da["aggiornata"])).total_seconds(), 1)
    except (TypeError, KeyError, ValueError):
        return None


def checkpoint(indice: list[dict]) -> dict:
    """T0, T1 e T2 dalle versioni registrate, con le versioni che il registratore ha perso.

    - T0: la prima versione con l'analisi iniziale conclusa; se manca, l'ultima prima
      della prima risposta dell'utente;
    - T2: la prima versione di export;
    - T1: l'ultima versione stabile (non in analisi) prima di T2; senza export,
      l'ultima versione stabile registrata.
    """
    indice = sorted(indice, key=lambda v: v["versione"])
    stabili = [v for v in indice if v["status"] not in IN_CORSO]
    t0 = next((v for v in indice if v["azione"] == ANALISI_FINITA), None)
    if t0 is None:
        prima_risposta = next((v["versione"] for v in indice
                               if v["azione"] == RISPOSTA_UTENTE), None)
        prima = [v for v in stabili if prima_risposta is None or v["versione"] < prima_risposta]
        t0 = prima[-1] if prima else None
    t2 = next((v for v in indice if v["azione"] == EXPORT), None)
    candidati_t1 = [v for v in stabili if t2 is None or v["versione"] < t2["versione"]]
    t1 = candidati_t1[-1] if candidati_t1 else None
    registrate = {v["versione"] for v in indice}
    perse = sorted(set(range(1, max(registrate) + 1)) - registrate) if registrate else []
    primo = indice[0] if indice else None
    return {"T0": t0 and t0["file"], "T1": t1 and t1["file"], "T2": t2 and t2["file"],
            "export": t2 is not None, "versioni_registrate": len(indice),
            "versioni_perse": perse,
            # Tempi d'orologio dal database: fra T0 e T2 includono anche l'operatore.
            "secondi": {"analisi_iniziale": _secondi(primo, t0), "da_T0_a_T1": _secondi(t0, t1),
                        "da_T1_a_T2": _secondi(t1, t2), "totale": _secondi(primo, t2 or t1)}}


def registra(dati: Path, uscita: Path, progetto: str, *, intervallo: float = 1.0,
             fino_a_export: bool = True, attesa_finale: float = 5.0,
             durata_massima: float | None = None, stampa: Callable = print) -> dict:
    """Registra finché una sessione del progetto esporta, o fino a Ctrl-C."""
    uscita.mkdir(parents=True, exist_ok=True)
    viste: dict[str, int] = {}
    indici: dict[str, list[dict]] = {}
    inizio, export_alle = time.monotonic(), None
    stampa(f"Registrazione delle sessioni del progetto {progetto} (Ctrl-C per fermare).")
    try:
        while True:
            for sessione, versione in versioni_correnti(dati, progetto).items():
                if viste.get(sessione) == versione:
                    continue
                dati_versione = leggi_versione(dati, sessione)
                voce = salva(uscita, dati_versione)
                viste[sessione] = dati_versione["versione"]
                indici.setdefault(sessione, []).append(voce)
                stampa(f"  {datetime.now():%H:%M:%S} sessione {sessione[:8]} "
                       f"v{voce['versione']}: {voce['azione']} → {voce['status']}")
                if voce["azione"] == EXPORT and export_alle is None:
                    export_alle = time.monotonic()
            if fino_a_export and export_alle and time.monotonic() - export_alle > attesa_finale:
                break
            if durata_massima and time.monotonic() - inizio > durata_massima:
                stampa("Durata massima raggiunta.")
                break
            time.sleep(intervallo)
    except KeyboardInterrupt:
        stampa("\nRegistrazione interrotta.")
    risultato = {}
    for sessione, indice in indici.items():
        punti = checkpoint(indice)
        (uscita / sessione[:8] / "checkpoint.json").write_text(json.dumps(
            {"sessione": sessione, **punti, "indice": indice}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        risultato[sessione] = punti
        stampa(f"Sessione {sessione[:8]}: T0 {punti['T0']}, T1 {punti['T1']}, T2 {punti['T2']}"
               + (f"; versioni perse {punti['versioni_perse']}" if punti["versioni_perse"]
                  else ""))
    return risultato


def carica_versione(percorso: Path) -> dict:
    with gzip.open(percorso, "rt", encoding="utf-8") as ingresso:
        return json.load(ingresso)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--progetto", required=True, help="ID del progetto nel laboratorio")
    parser.add_argument("--uscita", required=True, help="cartella della registrazione")
    parser.add_argument("--dati", default=str(DATI_LAB), help="cartella dati del laboratorio")
    parser.add_argument("--intervallo", type=float, default=1.0, help="secondi fra due letture")
    parser.add_argument("--continua-dopo-export", action="store_true",
                        help="non fermarsi al primo export")
    argomenti = parser.parse_args()
    registra(Path(argomenti.dati), Path(argomenti.uscita), argomenti.progetto,
             intervallo=argomenti.intervallo, fino_a_export=not argomenti.continua_dopo_export)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
