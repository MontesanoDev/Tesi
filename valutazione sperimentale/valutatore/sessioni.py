"""Bozze prodotte dall'app, lette in sola lettura dalla cartella dati di un'istanza.

Per ogni sessione di compilazione sullo stesso modulo del caso si recupera
l'ultima bozza esportata (bozza.docx), il report dei valori scritti
(report.json), modello, token e tempi dell'intera sessione (valutatore.consumi) e
i turni della chat che appartengono alla sessione.
"""

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from valutatore.caso import sha256
from valutatore.consumi import consumi


@dataclass
class Esecuzione:
    nome: str
    bozza: Path
    report: Path | None = None
    metadati: dict = field(default_factory=dict)
    turni: list[dict] = field(default_factory=list)


def _db(dati: Path) -> sqlite3.Connection:
    percorso = dati / "mapi.db"
    if not percorso.is_file():
        raise FileNotFoundError(f"database non trovato: {percorso}")
    return sqlite3.connect(f"file:{percorso}?mode=ro", uri=True)


def _turni(db: sqlite3.Connection, conversazione: str | None, sessione: str) -> list[dict]:
    """Turni della conversazione legati alla sessione, o senza sessione (messaggi liberi)."""
    if not conversazione:
        return []
    righe = db.execute(
        "SELECT question, answer, generation_status, model, total_tokens, created_at, "
        "json_extract(compilation_json, '$.session_id') FROM conversation_turns "
        "WHERE conversation_id = ? ORDER BY id", (conversazione,)).fetchall()
    return [{"domanda": q, "risposta": a, "esito": esito, "modello": modello, "token": token,
             "creato": creato} for q, a, esito, modello, token, creato, sid in righe
            if sid in (None, sessione)]


def _consumi(dati: Path, sessione: str) -> dict | None:
    try:
        return consumi(dati, sessione)
    except (OSError, ValueError, sqlite3.Error):
        return None


def da_cartella_dati(dati: str | Path, sha_originale: str,
                     sessione: str | list[str] | None = None,
                     ) -> tuple[list[Esecuzione], list[str]]:
    """Bozze esportate sul modulo del caso; `sessione` filtra per ID o prefisso (uno o più)."""
    dati = Path(dati).resolve()
    filtri = [sessione] if isinstance(sessione, str) else list(sessione or [])
    archivio = dati / "uploads"
    esecuzioni, scartate = [], []
    with _db(dati) as db:
        righe = db.execute(
            "SELECT id, project_id, created_at, state_json, conversation_id "
            "FROM compilation_sessions "
            "WHERE json_extract(state_json, '$.template_sha256') = ? ORDER BY created_at",
            (sha_originale,),
        ).fetchall()
        for sid, progetto, creata, stato, conversazione in righe:
            if filtri and not any(sid.startswith(f) for f in filtri):
                continue
            stato = json.loads(stato)
            generazione = stato.get("last_generation") or {}
            if not generazione.get("id"):
                scartate.append(f"{sid[:8]}: nessuna bozza esportata ({stato.get('status')})")
                continue
            riga = db.execute("SELECT storage_path FROM document_compilations WHERE id = ?",
                              (generazione["id"],)).fetchone()
            cartella = archivio / riga[0] if riga else None
            bozza = cartella / "bozza.docx" if cartella else None
            if bozza is None or not bozza.is_file():
                scartate.append(f"{sid[:8]}: file della bozza non trovato")
                continue
            modello = cartella / "template.docx"
            if modello.is_file() and sha256(modello) != sha_originale:
                scartate.append(f"{sid[:8]}: la bozza parte da un modulo diverso")
                continue
            gc = stato.get("global_compilation") or {}
            esecuzioni.append(Esecuzione(
                nome=sid[:8],
                bozza=bozza,
                report=cartella / "report.json" if (cartella / "report.json").is_file() else None,
                metadati={
                    "sessione": sid,
                    "progetto": progetto,
                    "creata": creata,
                    "esportata": generazione.get("created_at"),
                    "stato": stato.get("status"),
                    "profilo": gc.get("compilation_profile"),
                    "provider": gc.get("provider"),
                    "modello": gc.get("model"),
                    "chiamate_http": gc.get("http_calls"),
                    "secondi_ai": gc.get("ai_seconds"),
                    "token": gc.get("usage"),
                    "consumi": _consumi(dati, sid),
                },
                turni=_turni(db, conversazione, sid),
            ))
    return esecuzioni, scartate
