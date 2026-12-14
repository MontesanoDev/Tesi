"""Token e tempi di un'intera sessione di compilazione, letti in sola lettura.

Lo stato della sessione conserva i token della sola analisi iniziale: il dialogo,
l'instradamento dei messaggi e le verifiche delle risposte restano fuori. Qui si
sommano tutte le chiamate al modello, contando ciascuna una volta:

- analisi e dialogo: le risposte grezze del provider che l'app salva accanto
  alla sessione (http-response*.txt), con input, cache e output;
- decisioni iniziali: il loro result.json, che non ha una risposta grezza;
- chat: i token che l'app registra su ogni turno della conversazione
  (instradamento, verifica delle risposte, estrazioni). Per la chat l'app
  registra solo il totale, quindi input/cache/output sono quelli di analisi e dialogo.

File con un conteggio di token che non rientrano in queste regole (per esempio
un nuovo tipo di chiamata in un'architettura futura) non vengono sommati ma
elencati in `file_non_contati`, così lo storico segnala il conteggio incompleto.

I tempi vengono dalle revisioni della sessione: totale dalla creazione al primo
export, fasi AI dalle coppie *_start → revisione successiva, chat dalla durata
registrata di ogni instradamento. Il tempo dell'operatore è il resto.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

EXPORT = "global_draft_generate"
# Aggregati e copie di chiamate già contate altrove: non sono chiamate nuove.
AGGREGATI = {"metrics.json", "report.json", "result.json", "audit.json", "input.json",
             "effective-audit.json", "request.json"}
# Prefissi delle cartelle il cui result.json è la chiamata.
SENZA_RISPOSTA_GREZZA = ("initial-decisions",)


def _appiattisci(dati: dict, prefisso: str = "") -> dict:
    piatto = {}
    for chiave, valore in dati.items():
        if isinstance(valore, dict):
            piatto |= _appiattisci(valore, f"{prefisso}{chiave}.")
        else:
            piatto[f"{prefisso}{chiave}"] = valore
    return piatto


def _intero(*valori) -> int | None:
    return next((v for v in valori if type(v) is int), None)


def normalizza(usage: dict | None) -> dict | None:
    """Conteggi nello stesso formato per OpenAI/compatibili, DeepSeek, Claude e Gemini."""
    if not isinstance(usage, dict) or not usage:
        return None
    u = _appiattisci(usage)
    cache = _intero(u.get("prompt_tokens_details.cached_tokens"), u.get("prompt_cache_hit_tokens"),
                    u.get("cache_read_input_tokens"), u.get("cachedContentTokenCount"),
                    u.get("input_tokens_details.cached_tokens"))
    if "cache_read_input_tokens" in u or "cache_creation_input_tokens" in u:
        # Claude: input_tokens esclude la parte letta o scritta in cache.
        ingresso = sum(_intero(u.get(k)) or 0 for k in (
            "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    else:
        ingresso = _intero(u.get("prompt_tokens"), u.get("input_tokens"), u.get("promptTokenCount"))
    uscita = _intero(u.get("completion_tokens"), u.get("output_tokens"))
    if uscita is None and "candidatesTokenCount" in u:
        uscita = (_intero(u.get("candidatesTokenCount")) or 0) + \
            (_intero(u.get("thoughtsTokenCount")) or 0)
    totale = _intero(u.get("total_tokens"), u.get("totalTokenCount"))
    if totale is None and ingresso is not None and uscita is not None:
        totale = ingresso + uscita
    if totale is None:
        return None
    return {"totale": totale, "input": ingresso, "cache": cache, "output": uscita,
            "ragionamento": _intero(u.get("completion_tokens_details.reasoning_tokens"),
                                    u.get("output_tokens_details.reasoning_tokens"),
                                    u.get("thoughtsTokenCount"))}


def _usage_nel_testo(testo: str) -> dict | None:
    """L'ultimo oggetto "usage" di una risposta grezza (JSON o flusso di eventi)."""
    try:
        dati = json.loads(testo)
    except ValueError:
        dati = None
    if isinstance(dati, dict):
        return normalizza(dati.get("usage") or dati.get("usageMetadata"))
    decoder, trovato = json.JSONDecoder(), None
    for chiave in ('"usage"', '"usageMetadata"'):
        inizio = testo.find(chiave)
        while inizio != -1:
            posizione = testo.find(":", inizio) + 1
            while posizione and posizione < len(testo) and testo[posizione].isspace():
                posizione += 1
            try:
                trovato = normalizza(decoder.raw_decode(testo, posizione)[0]) or trovato
            except ValueError:
                pass
            inizio = testo.find(chiave, inizio + 1)
    return trovato


def _somma(voci: list[dict]) -> dict:
    somma = {"totale": 0, "input": 0, "cache": 0, "output": 0, "ragionamento": 0}
    for voce in voci:
        for chiave in somma:
            somma[chiave] += voce.get(chiave) or 0
    return somma


def _contiene_usage(percorso: Path) -> bool:
    try:
        testo = percorso.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return '"usage"' in testo or '"usageMetadata"' in testo


def chiamate_da_file(cartella: Path) -> dict:
    """Chiamate al modello salvate nella cartella della sessione, divise per fase."""
    fasi: dict[str, list[dict]] = {"analisi": [], "dialogo": []}
    non_contati, chat_secondi = [], 0.0
    if not cartella.is_dir():
        return {"fasi": fasi, "non_contati": [], "secondi_chat": None, "cartella": None}
    for percorso in sorted(cartella.rglob("*")):
        relativo = percorso.relative_to(cartella)
        if not percorso.is_file() or relativo.parts[0] == "segment-cache":
            continue
        fase = "dialogo" if "dialogue" in relativo.parts else "analisi"
        if percorso.name.startswith("http-response"):
            usage = _usage_nel_testo(percorso.read_text(encoding="utf-8", errors="ignore"))
            if usage:
                fasi[fase].append(usage | {"file": str(relativo)})
        elif (percorso.parent.name.startswith(SENZA_RISPOSTA_GREZZA)
              and percorso.name == "result.json"):
            risultato = json.loads(percorso.read_text(encoding="utf-8"))
            usage = normalizza(risultato.get("usage"))
            if usage:
                fasi[fase].append(usage | {"file": str(relativo)})
            # Il controllo semantico salva solo il totale: contato come input non in cache
            # (la sua uscita è al massimo 768 token). Assente nelle esecuzioni precedenti.
            for controllo in risultato.get("guard", []):
                totale = controllo.get("guard_total_tokens")
                if isinstance(totale, int) and totale > 0:
                    fasi[fase].append({"totale": totale, "input": totale, "cache": 0,
                                       "output": 0, "ragionamento": None,
                                       "file": f"{relativo}#guardia"})
        elif percorso.name == "trace.json" and "routing" in relativo.parts:
            # Instradamento della chat: i token sono già nel turno, qui serve la durata.
            secondi = json.loads(percorso.read_text(encoding="utf-8")).get("seconds")
            chat_secondi += secondi if isinstance(secondi, int | float) else 0
        elif percorso.name in AGGREGATI or percorso.name.startswith(("recovery-", "review-audit")):
            continue
        elif percorso.suffix in {".json", ".txt"} and _contiene_usage(percorso):
            non_contati.append(str(relativo))
    return {"fasi": fasi, "non_contati": non_contati, "secondi_chat": round(chat_secondi, 1),
            "cartella": str(cartella)}


def _json(percorso: Path) -> dict:
    try:
        dati = json.loads(percorso.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def parametri(analisi: Path) -> dict:
    """Come l'app ha davvero chiamato il modello nell'analisi iniziale.

    Servono a verificare le etichette dello storico: se una serie dice «100 campi per
    chiamata», qui si vede quanti campi ha ricevuto ogni chiamata.
    """
    report = _json(analisi / "segments" / "report.json")
    campi = [s.get("candidate_count") for s in report.get("segments", [])
             if type(s.get("candidate_count")) is int]
    richieste = sorted(analisi.glob("segments/*/request.json")) or \
        [analisi / "request.json"]
    richiesta = _json(richieste[0])
    thinking = richiesta.get("thinking")
    return {"segmenti": len(report["segments"]) if report.get("segments") else
            (1 if richiesta else None),
            "campi_per_segmento": campi, "campi_per_segmento_max": max(campi, default=None),
            "temperatura": richiesta.get("temperature"),
            "max_tokens": richiesta.get("max_tokens"),
            "thinking": thinking.get("type") if isinstance(thinking, dict) else thinking,
            "reasoning_effort": richiesta.get("reasoning_effort")}


def _istante(testo: str | None) -> datetime | None:
    try:
        istante = datetime.fromisoformat(testo)
    except (TypeError, ValueError):
        return None
    return istante if istante.tzinfo else istante.astimezone()


def tempi(revisioni: list[tuple[int, str | None, str]]) -> dict:
    """Secondi dalle revisioni (versione, azione, creata): totale e fasi AI."""
    righe = sorted((v, a, _istante(c)) for v, a, c in revisioni)
    righe = [r for r in righe if r[2] is not None]
    if not righe:
        return {"inizio": None, "totale": None, "analisi": None, "dialogo_ai": None,
                "export": False}
    fine = next((r for r in righe if r[1] == EXPORT), None)
    fasi = {"analisi": 0.0, "dialogo_ai": 0.0}
    for i, (_, azione, quando) in enumerate(righe[:-1]):
        if azione in {"global_analysis_start", "global_dialogue_start"}:
            durata = (righe[i + 1][2] - quando).total_seconds()
            fasi["analisi" if "analysis" in azione else "dialogo_ai"] += durata
    return {"inizio": righe[0][2].astimezone().isoformat(timespec="seconds"),
            "totale": round(((fine or righe[-1])[2] - righe[0][2]).total_seconds(), 1),
            **{k: round(v, 1) for k, v in fasi.items()}, "export": fine is not None}


def consumi(dati: str | Path, sessione: str) -> dict:
    """Token, chiamate e tempi di una sessione, anche se non ha esportato nulla."""
    dati = Path(dati)
    with sqlite3.connect(f"file:{dati / 'mapi.db'}?mode=ro", uri=True) as db:
        riga = db.execute("SELECT id, state_json, conversation_id FROM compilation_sessions "
                          "WHERE id = ? OR id LIKE ?", (sessione, f"{sessione}%")).fetchone()
        if riga is None:
            raise ValueError(f"sessione non trovata: {sessione}")
        sid, stato, conversazione = riga[0], json.loads(riga[1]), riga[2]
        revisioni = db.execute(
            "SELECT version, json_extract(event_json, '$.action'), created_at "
            "FROM compilation_session_revisions WHERE session_id = ?", (sid,)).fetchall()
        turni = db.execute(
            "SELECT total_tokens, generation_status FROM conversation_turns "
            "WHERE conversation_id = ? AND (json_extract(compilation_json, '$.session_id') = ? "
            "OR json_extract(compilation_json, '$.session_id') IS NULL)",
            (conversazione, sid)).fetchall() if conversazione else []
    gc = stato.get("global_compilation") or {}
    percorso = gc.get("artifact_path")
    cartella = (dati / "uploads" / percorso).parent if percorso else dati / "_assente_"
    file = chiamate_da_file(cartella)
    analisi, dialogo = _somma(file["fasi"]["analisi"]), _somma(file["fasi"]["dialogo"])
    chat = sum(t[0] for t in turni if type(t[0]) is int)
    note = []
    turni_senza = sum(1 for t in turni if type(t[0]) is not int)
    if turni_senza:
        note.append(f"{turni_senza} turni di chat senza conteggio dei token")
    if file["non_contati"]:
        note.append(f"{len(file['non_contati'])} file con token non attribuiti a una fase")
    stato_usage = normalizza(gc.get("usage"))
    if percorso is None:
        note.append("la sessione non ha una cartella di analisi")
    elif stato_usage and stato_usage["totale"] > analisi["totale"]:
        note.append("l'analisi registrata nello stato supera le risposte salvate: "
                    f"{stato_usage['totale']} contro {analisi['totale']}")
    secondi = tempi(revisioni)
    ai = [v for v in (secondi["analisi"], secondi["dialogo_ai"], file["secondi_chat"])
          if v is not None]
    secondi_ai = round(sum(ai), 1) if ai else None
    return {
        "sessione": sid,
        "inizio": secondi["inizio"],
        "modello": {"profilo": gc.get("compilation_profile"), "provider": gc.get("provider"),
                    "nome": gc.get("model")},
        "token": {"totale": analisi["totale"] + dialogo["totale"] + chat,
                  "analisi": analisi["totale"], "dialogo": dialogo["totale"], "chat": chat,
                  # Dettaglio noto solo per analisi e dialogo: la chat registra il totale.
                  "dettaglio_analisi_dialogo": {k: analisi[k] + dialogo[k]
                                                for k in ("input", "cache", "output",
                                                          "ragionamento")},
                  "completi": not note},
        "chiamate": {"analisi": len(file["fasi"]["analisi"]),
                     "dialogo": len(file["fasi"]["dialogo"]), "turni_chat": len(turni)},
        "secondi": {"totale": secondi["totale"], "analisi": secondi["analisi"],
                    "dialogo_ai": secondi["dialogo_ai"], "chat_ai": file["secondi_chat"],
                    "ai": secondi_ai,
                    "operatore": round(secondi["totale"] - secondi_ai, 1)
                    if secondi["totale"] is not None and secondi_ai is not None else None},
        "export": secondi["export"],
        "note": note,
        "file_non_contati": file["non_contati"],
        "parametri": parametri(dati / "uploads" / percorso) if percorso else {},
        "dettaglio_chiamate": file["fasi"],
    }
