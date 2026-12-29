"""Un'esecuzione completa via API, senza interfaccia: compilazione, dialogo, export, valutazione.

Usa il codice dell'app ordinaria (/home/montesano/tesi/backend) in-process, con dati
isolati per ogni esecuzione e il modello DeepSeek dell'API ufficiale (il profilo
«deepseek» dell'app ordinaria; la chiave passa solo in memoria, mai su disco).

Il percorso è quello dell'interfaccia:

1. progetto nuovo con le sole fonti autorizzate del caso e il modulo;
2. richiesta iniziale in chat con il modulo citato (come «@modulo»);
3. passi automatici della sessione finché la sessione li chiede (auto_continue);
4. dialogo: un operatore automatico legge il messaggio del sistema e invia solo voci
   del copione, testuali, scelte secondo il loro «quando usarla». Se nessuna voce è
   pertinente, o il sistema ha finito, invia la voce di export T2;
5. valutazione della bozza esportata e riga nello storico.

L'operatore è un modello separato (stesso provider, temperatura 0, senza ragionamento):
i suoi token sono registrati a parte e non entrano nei costi del sistema.

Dalla cartella «valutazione sperimentale», con l'ambiente del backend:

    ../backend/.venv/bin/python laboratorio/esegui_api.py --caso casi/craa-v1.json \\
        --serie baseline --run 1 --nota "codice di partenza"

Con LAB_BACKEND=<cartella backend di un worktree> il motore è quello del worktree (per
esempio un tag di rilascio); dati delle esecuzioni, chiave e valutatore restano quelli del
repository. Con --impronta la run si rifiuta se l'impronta del codice del motore non inizia
con quella attesa. Con --storico la riga va in quel file invece che in storico.csv.
"""

import argparse
import asyncio
import hashlib
import json
import mimetypes
import os
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

CARTELLA = Path(__file__).resolve().parents[1]
REPO = CARTELLA.parent
BACKEND = Path(os.environ.get("LAB_BACKEND") or REPO / "backend").resolve()
ORDINARIO = REPO / "backend" / "data" / "mapi.db"
DATI_VALUTAZIONE = REPO / "backend" / "data" / "valutazione"
PYTHON_VALUTATORE = CARTELLA / ".venv" / "bin" / "python"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(CARTELLA))

from valutatore.caso import carica  # noqa: E402

# Questo operatore risponde a una domanda alla volta: dal tag v7 le schede sono il dialogo
# predefinito dell'app e vanno spente. `esegui_schede.py` le riaccende.
os.environ["MAPI_DIALOGO_A_SCHEDE"] = "0"

# Tariffe DeepSeek per milione di token, fascia di punta (stima prudente, dicembre 2026).
TARIFFE = {"input_miss": 0.30, "input_hit": 0.006, "output": 1.20}
FINALI = {"FAILED"}


def _hash(percorso: Path) -> str:
    return hashlib.sha256(percorso.read_bytes()).hexdigest()


def _scrivi(percorso: Path, dati) -> None:
    percorso.write_text(json.dumps(dati, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def codice_app() -> dict:
    """Impronta del codice dell'app usato davvero, comprese le modifiche non committate."""
    file = sorted(p for p in (BACKEND / "app").rglob("*.py") if "__pycache__" not in p.parts)
    h = hashlib.sha256()
    for p in file:
        h.update(str(p.relative_to(BACKEND)).encode())
        h.update(p.read_bytes())
    git = lambda *a: subprocess.run(["git", "-C", str(BACKEND.parent), *a],  # noqa: E731
                                     capture_output=True, text=True, check=False).stdout.strip()
    return {"sha256_backend_app": h.hexdigest(), "file": len(file),
            "commit": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "tag": git("tag", "--points-at", "HEAD").replace("\n", " "),
            "cartella": str(BACKEND.parent)}


def profilo_deepseek():
    """Il profilo DeepSeek dell'app ordinaria, letto in sola lettura; la chiave resta in memoria."""
    from app.ai_profiles import _decrypt
    from app.config import AISettings

    os.environ["MAPI_DB_PATH"] = str(ORDINARIO)  # la chiave di cifratura sta accanto al database
    with sqlite3.connect(f"file:{ORDINARIO}?mode=ro", uri=True) as db:
        righe = db.execute("SELECT model, base_url, encrypted_api_key, context_window "
                           "FROM ai_profiles WHERE provider='deepseek' "
                           "AND encrypted_api_key IS NOT NULL").fetchall()
    if len(righe) != 1:
        raise SystemExit("Serve un unico profilo DeepSeek con chiave nell'app ordinaria")
    modello, indirizzo, cifrata, contesto = righe[0]
    if urlsplit(indirizzo).hostname != "api.deepseek.com":
        raise SystemExit(f"Il profilo DeepSeek non punta all'API ufficiale: {indirizzo}")
    return AISettings(api_key=_decrypt(cifrata), model=modello, base_url=indirizzo,
                      provider="deepseek", context_window=contesto)


async def chiama(profilo, messaggi, max_tokens=400):
    import httpx
    from app.ai_transport import post_chat

    async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10)) as client:
        risposta = await post_chat(client, profilo, {
            "model": profilo.model, "messages": messaggi, "max_tokens": max_tokens,
            "temperature": 0, "thinking": {"type": "disabled"},
            "response_format": {"type": "json_object"}})
    risposta.raise_for_status()
    dati = risposta.json()
    return dati["choices"][0]["message"]["content"], dati.get("usage") or {}


OPERATORE = """Sei l'operatore di un protocollo di valutazione. Un sistema sta compilando \
un modulo e ti scrive. Tu puoi rispondere SOLO con voci di un copione, scegliendole per id. Regole:
- scegli le voci il cui «quando» corrisponde a ciò che il sistema chiede o segnala ADESSO;
- se il sistema chiede più argomenti insieme puoi scegliere più voci, ognuna una volta;
- non scegliere voci per argomenti che il sistema non ha chiesto;
- scegli l'export (id {export}) se il sistema dice di aver finito, propone o chiede di \
confermare l'export della bozza, si è fermato, oppure se nessuna voce corrisponde;
- non scegliere l'export insieme ad altre voci.
Rispondi in JSON: {{"voci": ["id", ...], "motivo": "breve"}}."""


async def operatore(profilo, copione, messaggio_sistema, gia_inviate, richiesta=""):
    voci = [*copione.get("answers", []), *copione.get("clarifications", [])]
    export = copione["export"]["id"]
    elenco = "\n".join(f"- id {v['id']}: quando: {v['when']}" for v in voci)
    elenco += f"\n- id {export}: quando: {copione['export']['when']}"
    # Copione con l'errata del 16/12/2026: la voce «decisione già comunicata» si riconosce solo
    # sapendo che cosa diceva la richiesta iniziale, che l'operatore ha già inviato.
    inviata = (f"Richiesta iniziale che hai già inviato:\n<<<\n{richiesta}\n>>>\n\n"
               if copione.get("errata") and richiesta else "")
    utente = (f"Voci del copione:\n{elenco}\n\n{inviata}Voci già inviate (con quante volte): "
              f"{json.dumps(gia_inviate, ensure_ascii=False)}\n\n"
              f"Messaggio del sistema:\n<<<\n{messaggio_sistema}\n>>>")
    testo, usage = await chiama(profilo, [
        {"role": "system", "content": OPERATORE.format(export=export)},
        {"role": "user", "content": utente}])
    try:
        scelta = json.loads(testo)
        ids = [i for i in scelta.get("voci", []) if isinstance(i, str)]
    except (json.JSONDecodeError, AttributeError):
        scelta, ids = {"motivo": f"risposta non JSON: {testo[:200]}"}, []
    noti = {v["id"]: v["answer"] for v in voci} | {export: copione["export"]["answer"]}
    ids = list(dict.fromkeys(i for i in ids if i in noti))
    # Una voce già inviata due volte non si ripete: il sistema si è fermato su quel punto.
    ids = [i for i in ids if gia_inviate.get(i, 0) < 2]
    if not ids or export in ids:
        ids = [export]
    return ids, "\n\n".join(noti[i] for i in ids), scelta.get("motivo", ""), usage


def costo(usage: dict) -> float:
    hit = usage.get("cache") or 0
    miss = (usage.get("input") or 0) - hit
    return round((miss * TARIFFE["input_miss"] + hit * TARIFFE["input_hit"]
                  + (usage.get("output") or 0) * TARIFFE["output"]) / 1e6, 6)


async def esegui(argomenti) -> int:
    caso = carica(argomenti.caso)
    copione = json.loads(caso.copione.read_text(encoding="utf-8"))
    richiesta = caso.richiesta_iniziale.read_text(encoding="utf-8").strip()
    nome = f"{caso.id}-run{argomenti.run}"
    cartella = CARTELLA / "esecuzioni" / f"serie-{argomenti.serie}" / nome
    dati = DATI_VALUTAZIONE / argomenti.serie / nome
    if cartella.exists() or dati.exists():
        raise SystemExit(f"Esecuzione già presente: {cartella} o {dati}")
    impronta = codice_app()["sha256_backend_app"]
    if argomenti.impronta and not impronta.startswith(argomenti.impronta):
        raise SystemExit(f"Impronta del motore {impronta[:12]} diversa da quella attesa "
                         f"{argomenti.impronta} ({BACKEND})")

    profilo = profilo_deepseek()
    if argomenti.modello:
        profilo = type(profilo)(**{**profilo.__dict__, "model": argomenti.modello})
    cartella.mkdir(parents=True)
    dati.mkdir(parents=True)
    os.environ.update(MAPI_DB_PATH=str(dati / "mapi.db"), MAPI_STORAGE_PATH=str(dati / "uploads"),
                      MAPI_KNOWLEDGE_PATH=str(dati / "knowledge"),
                      DEEPSEEK_API_KEY=profilo.api_key, DEEPSEEK_MODEL=profilo.model,
                      DEEPSEEK_BASE_URL=profilo.base_url)
    os.environ.pop("MAPI_COMPILATION_PROFILE", None)

    import httpx
    from app.db import init_database
    from app.main import app
    from app.retrieval_settings import RetrievalInput, save_settings

    init_database()
    save_settings(RetrievalInput(backend="fts5"))
    ambiente = {"esecuzione": nome,
                "inizio": datetime.now().astimezone().isoformat(timespec="seconds"),
                "codice_app": codice_app(),
                "modello_usato": {"provider": profilo.provider, "indirizzo": profilo.base_url,
                                  "modello": profilo.model,
                                  "finestra_contesto": profilo.context_window},
                "tariffe_usd_per_milione": TARIFFE, "dati": str(dati)}
    _scrivi(cartella / "esecuzione.json", ambiente)
    turni, operatore_usage = [], []
    inviate: dict[str, int] = {}
    t0 = time.monotonic()

    def checked(r):
        if r.is_error:
            raise RuntimeError(f"{r.request.method} {r.request.url.path}: {r.status_code} "
                               f"{r.text[:500]}")
        return r.json()

    sources = json.loads((caso.radice / caso.manifest["sources"]).read_text(encoding="utf-8"))
    ammessi = set(caso.manifest["authorized_model_input_files"])
    esito = "senza export"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://lab",
                                 timeout=None) as api:
        async def carica_file(percorso, rel, campi=None):
            assert rel in ammessi, f"file fuori dal perimetro del caso: {rel}"
            corpo = (caso.radice / rel).read_bytes()
            assert hashlib.sha256(corpo).hexdigest() == caso.manifest["files"][rel], rel
            tipo = mimetypes.guess_type(rel)[0] or "application/octet-stream"
            return checked(await api.post(percorso, files={"file": (Path(rel).name, corpo, tipo)},
                                          data=campi or {}))

        progetto = checked(await api.post("/api/projects", json={
            "title": caso.progetto.get("titolo", caso.id),
            "description": caso.progetto.get("descrizione", "")}))
        base = f"/api/projects/{progetto['id']}"
        for fonte in sources:
            if fonte["scope"] == "global":
                await carica_file("/api/global-knowledge/files", fonte["path"],
                                  {"category": fonte["category"]})
            else:
                await carica_file(base + "/files", fonte["path"])
        modulo = await carica_file(base + "/forms", caso.manifest["form"])

        async def sessione(sid):
            return checked(await api.get(f"{base}/compilation-sessions/{sid}"))

        async def passi_automatici(stato):
            passi = 0
            while (stato["chat"]["auto_continue"] and not stato["chat"]["paused"]
                   and stato["status"] not in FINALI and passi < 12):
                inizio = time.monotonic()
                risposta = await api.post(f"{base}/compilation-sessions/{stato['id']}/resolve",
                                          json={"version": stato["version"], "automatic": True})
                passi += 1
                print(f"  passo automatico {passi}: {risposta.status_code} "
                      f"in {time.monotonic() - inizio:.0f} s", flush=True)
                stato = await sessione(stato["id"])
                if risposta.is_error:
                    break
            return stato

        async def invia(testo, stato=None, conversazione=None):
            corpo = {"question": testo, "request_id": uuid.uuid4().hex,
                     "conversation_id": conversazione}
            if stato is None:
                corpo["document_id"] = modulo["id"]
            else:
                corpo |= {"compilation_session_id": stato["id"],
                          "compilation_version": stato["version"]}
            inizio = time.monotonic()
            risposta = checked(await api.post(base + "/answer", json=corpo))
            return risposta, time.monotonic() - inizio

        print(f"{nome}: richiesta iniziale", flush=True)
        risposta, durata = await invia(richiesta)
        conversazione = risposta["conversation_id"]
        sid = (risposta.get("compilation") or {}).get("session_id")
        turni.append({"utente": "richiesta_iniziale", "sistema": risposta.get("answer"),
                      "secondi": round(durata, 1)})
        if not sid:
            print("La richiesta iniziale non ha avviato una compilazione.", flush=True)
            _scrivi(cartella / "dialogo-operatore.json", turni)
            return 1
        stato = await passi_automatici(await sessione(sid))
        ultimo_testo = risposta.get("answer") or ""
        for turno in range(1, argomenti.max_turni + 1):
            if stato.get("last_generation") or stato["status"] in FINALI:
                break
            dialogo = (stato.get("global_compilation") or {}).get("dialogue") or {}
            messaggio = dialogo.get("message") or ""
            testo_sistema = "\n\n".join(t for t in dict.fromkeys([ultimo_testo, messaggio]) if t)
            ids, testo, motivo, usage = await operatore(profilo, copione, testo_sistema, inviate,
                                                       richiesta)
            operatore_usage.append(usage)
            for i in ids:
                inviate[i] = inviate.get(i, 0) + 1
            print(f"  turno {turno}: operatore → {', '.join(ids)} ({motivo[:90]})", flush=True)
            risposta, durata = await invia(testo, stato, conversazione)
            ultimo_testo = risposta.get("answer") or ""
            turni.append({"turno": turno, "messaggio_sistema": testo_sistema, "voci": ids,
                          "motivo_operatore": motivo, "sistema": ultimo_testo,
                          "esito_generazione": risposta.get("generation_status"),
                          "secondi": round(durata, 1)})
            stato = await passi_automatici(await sessione(sid))
        stato = await sessione(sid)
        if stato.get("last_generation"):
            esito = "esportata"
        _scrivi(cartella / "stato-finale.json", stato)
    secondi = round(time.monotonic() - t0, 1)
    _scrivi(cartella / "dialogo-operatore.json", turni)
    from valutatore.consumi import normalizza  # solo per i token dell'operatore

    op = [normalizza(u) or {} for u in operatore_usage]
    ambiente |= {"fine": datetime.now().astimezone().isoformat(timespec="seconds"), "esito": esito,
                 "sessione": sid, "progetto": progetto["id"], "secondi_driver": secondi,
                 "voci_inviate": inviate,
                 "operatore": {"chiamate": len(op), "token": sum(u.get("totale") or 0 for u in op),
                               "costo_usd": round(sum(costo(u) for u in op), 6)}}
    _scrivi(cartella / "esecuzione.json", ambiente)
    print(f"{nome}: {esito} in {secondi} s; sessione {sid[:8]}", flush=True)

    # Valutazione e storico con l'ambiente del valutatore (sacreBLEU).
    if esito == "esportata":
        subprocess.run([str(PYTHON_VALUTATORE), "-m", "valutatore", "valuta", "--caso",
                        argomenti.caso, "--dati", str(dati), "--sessione", sid, "--uscita",
                        str(cartella / "valutazione")], cwd=CARTELLA, check=False)
    subprocess.run([str(PYTHON_VALUTATORE), str(Path(__file__).with_name("storico_api.py")),
                    "--caso", argomenti.caso, "--dati", str(dati), "--sessione", sid,
                    "--serie", argomenti.serie, "--run", str(argomenti.run),
                    "--nota", argomenti.nota, "--cartella", str(cartella),
                    *(["--storico", argomenti.storico] if argomenti.storico else []),
                    *sum((["--etichetta", e] for e in argomenti.etichetta or []), [])],
                   cwd=CARTELLA, check=True)
    return 0 if esito == "esportata" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--caso", required=True)
    parser.add_argument("--serie", required=True)
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--nota", default="")
    parser.add_argument("--etichetta", action="append", metavar="CHIAVE=VALORE")
    parser.add_argument("--max-turni", type=int, default=8)
    parser.add_argument("--modello", help="modello DeepSeek diverso da quello del profilo")
    parser.add_argument("--impronta", help="prefisso atteso dell'impronta di backend/app")
    parser.add_argument("--storico", help="file dello storico (predefinito: storico.csv)")
    return asyncio.run(esegui(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
