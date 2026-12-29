"""Valutazione della chat RAG sul set rag-v1: indice, piani, ricerca, risposte, giudice.

Una fase per volta, ognuna in un processo: embedding e chiamate al modello non girano insieme.
Ogni riga si salva appena pronta e una fase interrotta riprende da dove era.

    python esegui.py indice     # corpus in un database e una collezione Qdrant separati
    python esegui.py piani      # le ricerche che il router di produzione scrive per ogni domanda
    python esegui.py ricerca    # top-10 della domanda, e ricerche del router, per configurazione
    python esegui.py risposte   # risposta di produzione, sulle ricerche già salvate
    python esegui.py giudice    # RAGAS, nel suo ambiente Python

Variabili: RAG_APP (repository dell'app ordinaria: chiave DeepSeek e cartelle dei dati), RAG_SET
(cartella rag-v1, in sola lettura), RAG_PYTHON_RAGAS (Python con RAGAS installato).
"""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

QUI = Path(__file__).resolve().parent
REPO = QUI.parents[1]
APP = Path(os.environ.get("RAG_APP") or REPO).resolve()
SET = Path(os.environ.get("RAG_SET") or Path.home() / "tesi-test" / "rag-v1").resolve()
DATI = APP / "backend" / "data" / "valutazione" / "rag-v1"
USCITA = APP / "valutazione sperimentale" / "esecuzioni" / "rag-v1"
sys.path[:0] = [str(QUI), str(REPO / "valutazione sperimentale" / "laboratorio")]

import esegui_api as lab  # noqa: E402
import misure  # noqa: E402

CONFIGURAZIONI = ("bm25", "denso", "ibrido")
AZIENDA = ("generalita-mapi.md", "visura-mapi-ingegneria-simulata.pdf", "integrazione-company.md")
BUDGET = 2.0
TENTATIVI = 3
INSIEME = 4


def righe(nome):
    percorso = USCITA / nome
    return [json.loads(r) for r in percorso.read_text(encoding="utf-8").splitlines()] \
        if percorso.exists() else []


def salva(nome, riga):
    with (USCITA / nome).open("a", encoding="utf-8") as f:
        f.write(json.dumps(riga, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def leggi(nome):
    return json.loads((USCITA / nome).read_text(encoding="utf-8"))


def scrivi(nome, dati):
    (USCITA / nome).write_text(json.dumps(dati, ensure_ascii=False, indent=1) + "\n",
                               encoding="utf-8")


def speso():
    return sum(r.get("costo_usd") or 0 for nome in ("piani.jsonl", "risposte.jsonl", "ragas.jsonl")
               for r in righe(nome))


def controlla_set():
    """Domande e corpus devono avere le impronte congelate."""
    for riga in (SET / "HASH-CONGELAMENTO.txt").read_text(encoding="utf-8").splitlines():
        impronta, nome = riga.split(maxsplit=1)
        if hashlib.sha256((SET / nome).read_bytes()).hexdigest() != impronta:
            raise SystemExit(f"{nome}: diverso dal set congelato")


def domande():
    return [json.loads(r) for r in (SET / "domande.jsonl").read_text(encoding="utf-8").splitlines()]


def ambiente():
    lab.ORDINARIO = APP / "backend" / "data" / "mapi.db"
    profilo = lab.profilo_deepseek()
    DATI.mkdir(parents=True, exist_ok=True)
    USCITA.mkdir(parents=True, exist_ok=True)
    os.environ.update(MAPI_DB_PATH=str(DATI / "mapi.db"), MAPI_STORAGE_PATH=str(DATI / "uploads"),
                      MAPI_KNOWLEDGE_PATH=str(DATI / "knowledge"), DEEPSEEK_API_KEY=profilo.api_key,
                      DEEPSEEK_MODEL=profilo.model, DEEPSEEK_BASE_URL=profilo.base_url)
    os.environ.pop("MAPI_RICERCA", None)
    return profilo


async def indice(profilo):
    import httpx
    from app.db import connection, init_database
    from app.ingestion import CHUNK_OVERLAP, CHUNK_SIZE
    from app.main import app
    from app.retrieval_settings import RetrievalInput, resolve_settings, save_settings
    from app.vector_retrieval import corpus, run_vector_search

    if (USCITA / "indice.json").exists():
        raise SystemExit("Indice già creato")
    init_database()
    save_settings(RetrievalInput(backend="qdrant", embedding_model="bge-m3"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://rag",
                                 timeout=None) as api:
        risposta = await api.post("/api/projects", json={
            "title": "rag-v1", "description": "Corpus della valutazione della chat"})
        risposta.raise_for_status()
        progetto = risposta.json()["id"]
        # L'app aggiunge a ogni progetto un documento con titolo e descrizione: non è nel corpus.
        with connection() as db:
            db.execute("DELETE FROM document_chunks WHERE file_id IN "
                       "(SELECT id FROM project_files WHERE kind='artifact')")
        for file in sorted((SET / "corpus").iterdir()):
            globale = file.name in AZIENDA
            tipo = "text/markdown" if file.suffix == ".md" else "application/pdf"
            risposta = await api.post(
                "/api/global-knowledge/files" if globale else f"/api/projects/{progetto}/files",
                files={"file": (file.name, file.read_bytes(), tipo)},
                data={"category": "company"} if globale else {})
            risposta.raise_for_status()
    inizio = time.perf_counter()
    stato = run_vector_search(resolve_settings())
    secondi = time.perf_counter() - inizio
    frammenti = corpus()
    per_file = {}
    for f in frammenti:
        per_file[f["source_name"]] = per_file.get(f["source_name"], 0) + 1
    if sorted(per_file) != sorted(f.name for f in (SET / "corpus").iterdir()):
        raise SystemExit(f"L'indice non coincide con il corpus: {sorted(per_file)}")
    riferimenti = {}
    for d in domande():
        riferimenti[d["id"]] = []
        for fonte in d["fonti"]:
            ids, regola = misure.rilevanti(fonte, frammenti)
            riferimenti[d["id"]].append({"file": fonte["file"], "regola": regola,
                                         "frammenti": sorted(ids)})
    scrivi("rilevanti.json", riferimenti)
    scrivi("indice.json", {
        "creato": datetime.now().astimezone().isoformat(timespec="seconds"), "progetto": progetto,
        "codice_app": lab.codice_app(), "frammento": CHUNK_SIZE, "sovrapposizione": CHUNK_OVERLAP,
        "collezione": stato, "frammenti_per_file": per_file, "secondi_embedding": round(secondi, 1),
        "modello_risposte": {"provider": profilo.provider, "modello": profilo.model,
                             "indirizzo": profilo.base_url},
        "tariffe_usd_per_milione": lab.TARIFFE})
    print(json.dumps(per_file, ensure_ascii=False, indent=1), stato, f"{secondi:.0f} s")
    print({r["regola"]: sum(x["regola"] == r["regola"] for v in riferimenti.values() for x in v)
           for v in riferimenti.values() for r in v})


USO: ContextVar[list] = ContextVar("uso")


def misura_uso():
    """Registra i token di ogni chiamata al modello fatta dal codice di produzione."""
    from app import generation

    originale = generation.post_chat

    async def con_uso(*a, **k):
        risposta = await originale(*a, **k)
        try:
            USO.get().append(risposta.json().get("usage") or {})
        except (LookupError, ValueError):
            pass
        return risposta

    generation.post_chat = con_uso


def consumo():
    from valutatore.consumi import normalizza

    uso = [normalizza(u) or {} for u in USO.get()]
    somma = {k: sum(u.get(k) or 0 for u in uso) for k in ("input", "cache", "output")}
    return {"chiamate": len(uso), **somma, "costo_usd": lab.costo(somma)}


async def in_parallelo(lavori):
    """Pochi alla volta: è solo attesa di rete. Si ferma prima di superare il budget."""
    semaforo = asyncio.Semaphore(INSIEME)

    async def uno(lavoro):
        async with semaforo:
            if speso() >= BUDGET:
                raise SystemExit(f"Budget di {BUDGET} $ raggiunto")
            await lavoro()

    await asyncio.gather(*(uno(x) for x in lavori))


async def piani(profilo):
    """Il router scrive le ricerche una volta sola: le tre configurazioni usano le stesse."""
    from app.config import use_ai_settings
    from app.intents import ChatDecision, plan_chat_turn

    misura_uso()
    fatti = {r["id"] for r in righe("piani.jsonl")}

    async def uno(d):
        USO.set([])
        for tentativo in range(1, TENTATIVI + 1):
            try:
                with use_ai_settings(profilo):
                    piano = await plan_chat_turn(d["domanda"], [], [])
                break
            except Exception as exc:  # noqa: BLE001 - rete o formato: si riprova, poi si vede
                print(d["id"], "tentativo", tentativo, type(exc).__name__, exc, flush=True)
                if tentativo == TENTATIVI:
                    raise
        if not isinstance(piano.decision, ChatDecision):
            raise TypeError(f"{d['id']}: decisione inattesa {type(piano.decision).__name__}")
        salva("piani.jsonl", {"id": d["id"], "decisione": piano.decision.model_dump(mode="json"),
                              "modello": piano.model, "token": piano.total_tokens,
                              "tentativi": tentativo, **consumo()})

    await in_parallelo([lambda d=d: uno(d) for d in domande() if d["id"] not in fatti])
    print(f"piani: {len(righe('piani.jsonl'))}, speso {speso():.4f} $")


def frammento(e):
    return {k: e[k] for k in ("chunk_id", "source_name", "chunk_index", "relevance", "content")}


async def ricerca(_profilo):
    from app.retrieval import search_project_evidence

    progetto = leggi("indice.json")["progetto"]
    decisioni = {r["id"]: r["decisione"] for r in righe("piani.jsonl")}
    fatte = {(r["id"], r["configurazione"]) for r in righe("ricerca.jsonl")}
    for d in domande():
        for c in CONFIGURAZIONI:
            if (d["id"], c) in fatte:
                continue
            inizio = time.perf_counter()
            primi = search_project_evidence(progetto, d["domanda"], misure.PROFONDITA, mode=c)
            secondi = time.perf_counter() - inizio
            # Come in produzione: quattro frammenti per ricerca del router, senza vicini.
            del_router = {q: search_project_evidence(progetto, q, 4, mode=c)
                          for q in decisioni[d["id"]].get("queries") or []}
            salva("ricerca.jsonl", {
                "id": d["id"], "configurazione": c, "secondi": round(secondi, 3),
                "top10": [frammento(e) for e in primi], "ricerche_router": del_router})
    print(f"ricerche: {len(righe('ricerca.jsonl'))}")


async def risposte(_profilo):
    """L'endpoint di produzione, con il piano e le ricerche già salvati al posto delle chiamate."""
    from app import main
    from app.intents import ChatDecision, PlannedTurn
    from app.schemas import QuestionRequest

    misura_uso()
    progetto = leggi("indice.json")["progetto"]
    piani_salvati = {r["id"]: r for r in righe("piani.jsonl")}
    trovati = {(r["id"], r["configurazione"]): r["ricerche_router"] for r in righe("ricerca.jsonl")}
    fatte = {(r["id"], r["configurazione"]) for r in righe("risposte.jsonl")}
    attuale: ContextVar[tuple] = ContextVar("attuale")

    async def piano(*_a, **_k):
        r = piani_salvati[attuale.get()[0]]
        return PlannedTurn(ChatDecision.model_validate(r["decisione"]), r["modello"], r["token"])

    def cerca(_progetto, query, limit=4, include_neighbors=False, *, target="source", form_id=None,
              document_id=None):
        if limit != 4 or include_neighbors or target != "source" or form_id or document_id:
            raise ValueError("Ricerca diversa da quelle salvate")
        return trovati[attuale.get()][query]

    main.plan_chat_turn, main.search_project_evidence = piano, cerca

    async def una(d, c):
        attuale.set((d["id"], c))
        USO.set([])
        for tentativo in range(1, TENTATIVI + 1):
            inizio = time.perf_counter()
            r = await main.project_answer(progetto, QuestionRequest(question=d["domanda"]))
            secondi = time.perf_counter() - inizio
            if r["generation_status"] != "failed":
                break  # Una risposta ottenuta non si ripete mai.
            print(d["id"], c, "tentativo", tentativo, r["notice"], flush=True)
        salva("risposte.jsonl", {
            "id": d["id"], "tipo": d["tipo"], "configurazione": c, "domanda": d["domanda"],
            "stato": r["generation_status"], "risposta": r["answer"], "citazioni": r["citations"],
            "mancanti": r["missing_information"], "nota": r["notice"], "modello": r["model"],
            "contesti": [{k: e[k] for k in ("chunk_id", "source_name", "chunk_index", "content")}
                         for e in r["evidence"]],
            "secondi": round(secondi, 2), "tentativi": tentativo, **consumo()})

    await in_parallelo([lambda d=d, c=c: una(d, c) for d in domande() for c in CONFIGURAZIONI
                        if (d["id"], c) not in fatte])
    print(f"risposte: {len(righe('risposte.jsonl'))}, speso {speso():.4f} $")


async def giudice(profilo):
    python = os.environ.get("RAG_PYTHON_RAGAS") or sys.executable
    codice = subprocess.run(
        [python, str(QUI / "giudice.py"), str(USCITA), str(SET / "domande.jsonl"),
         str(BUDGET - speso()), json.dumps(lab.TARIFFE)],
        env={**os.environ, "DEEPSEEK_API_KEY": profilo.api_key}, check=False).returncode
    if codice:
        raise SystemExit(codice)
    print(f"ragas: {len(righe('ragas.jsonl'))} valori, speso in tutto {speso():.4f} $")


if __name__ == "__main__":
    fasi = {f.__name__: f for f in (indice, piani, ricerca, risposte, giudice)}
    if len(sys.argv) != 2 or sys.argv[1] not in fasi:
        raise SystemExit(__doc__)
    controlla_set()
    asyncio.run(fasi[sys.argv[1]](ambiente()))
