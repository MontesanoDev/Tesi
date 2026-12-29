"""Esperimento aggiuntivo, deciso dopo la misura su rag-v1: le stesse 35 domande come le farebbe
un utente (`rag-v2-naturali`). Solo ricerca: nessuna risposta generata, nessun RAGAS.

    python naturali.py piani      # le ricerche che il router scrive per le domande v2
    python naturali.py ricerca    # classifiche dei tre motori, domande v1 e v2, tutti i percorsi
    python naturali.py tabelle    # tabelle-v2.md e tabelle-v2.tex

Indice, etichette di rilevanza e misure sono quelli di `esegui.py indice` e `misure.py`: qui si
leggono soltanto. I risultati di rag-v1 non vengono mai riscritti.
"""

import asyncio
import json
import os
import sys
from itertools import combinations
from pathlib import Path

import esegui
import misure
import rapporto

V1 = esegui.USCITA
V2 = V1.parent / "rag-v2-naturali"
SET_V2 = Path(os.environ.get("RAG_SET_V2") or Path.home() / "tesi-test" / "rag-v2-naturali")
BUDGET = 0.5
MOTORI = rapporto.CONFIGURAZIONI
NOMI = rapporto.NOMI
MISURE = rapporto.MISURE
# app: come nella chat, con le ricerche del router. originale: la domanda al motore, senza
# riscrittura. controllo: le ricerche del router con la profondità di `originale`.
PERCORSI = {"originale": "senza riscrittura", "app": "con riscrittura"}


def domande_v2():
    """Le domande naturali, solo se il set è quello congelato e cambia davvero solo la domanda."""
    impronta, nome = (SET_V2 / "HASH-CONGELAMENTO.txt").read_text(encoding="utf-8").split()
    corpo = (SET_V2 / nome).read_bytes()
    if esegui.hashlib.sha256(corpo).hexdigest() != impronta:
        raise SystemExit(f"{nome}: diverso dal set congelato")
    nuove = [json.loads(r) for r in corpo.decode("utf-8").splitlines()]
    vecchie = {d["id"]: d for d in domande_v1()}
    uguali = ("tipo", "risposta_attesa", "fonti")
    if {d["id"] for d in nuove} != set(vecchie) or any(
            d[k] != vecchie[d["id"]][k] for d in nuove for k in uguali):
        raise SystemExit("Le domande v2 non corrispondono a quelle di rag-v1")
    return nuove


def domande_v1():
    return [json.loads(r) for r in (esegui.SET / "domande.jsonl").read_text(
        encoding="utf-8").splitlines() if json.loads(r)["fonti"]]


async def piani(profilo):
    """Lo stesso router di rag-v1, una volta per domanda."""
    V2.mkdir(parents=True, exist_ok=True)
    esegui.USCITA, esegui.BUDGET, esegui.domande = V2, BUDGET, domande_v2
    await esegui.piani(profilo)


def cercate(decisione, domanda):
    """Le ricerche che la chat farebbe nelle fonti; nessuna se il router sceglie un'altra strada."""
    from app.intents import ChatDecision, route_availability_request

    d = route_availability_request(ChatDecision.model_validate(decisione), domanda, [])
    return d.queries if d.action == "retrieve" and d.target == "source" else []


def ordinate(progetto, query, limite, settings):
    """Le classifiche dei tre motori prima del rinvio dei frammenti adiacenti."""
    from app.repository import rank_project_evidence
    from app.retrieval import reciprocal_rank_fusion
    from app.retrieval_documents import document_evidence
    from app.vector_retrieval import run_vector_search

    parole = rank_project_evidence(progetto, query, limite)
    densa = [document_evidence(d) for d in run_vector_search(
        settings, progetto, query, limite, ranking=True)]
    return {"bm25": parole, "denso": densa, "ibrido": reciprocal_rank_fusion([parole, densa])}


def percorsi(progetto, domanda, queries, motore, cerca):
    """{percorso: classifica}; `cerca(query, limite, motore)` è la ricerca da usare."""
    from app.retrieval import expand_evidence_context, merge_evidence_results

    # Gli stessi due passi della chat: quattro frammenti tra tutte le ricerche, poi i vicini.
    ancore = merge_evidence_results([cerca(q, 4, motore) for q in queries], limit=4)
    liste = {"originale": cerca(domanda, misure.PROFONDITA, motore),
             "app": expand_evidence_context(progetto, ancore, max_results=8) if ancore else [],
             "controllo": merge_evidence_results(
                 [cerca(q, misure.PROFONDITA, motore) for q in queries], limit=misure.PROFONDITA)}
    return {nome: [e["chunk_id"] for e in lista] for nome, lista in liste.items()}


async def ricerca(_profilo):
    from app.retrieval import search_project_evidence
    from app.retrieval_settings import resolve_settings
    from app.vector_retrieval import run_vector_search

    indice = json.loads((V1 / "indice.json").read_text(encoding="utf-8"))
    progetto, settings = indice["progetto"], resolve_settings()
    stato = run_vector_search(settings)
    if stato != {**indice["collezione"], "updated_chunks": 0}:
        raise SystemExit(f"L'indice non è quello di rag-v1: {stato}")
    codice = esegui.lab.codice_app()["sha256_backend_app"]
    if codice != indice["codice_app"]["sha256_backend_app"]:
        raise SystemExit("Il codice dell'app non è quello di rag-v1")
    esegui.USCITA = V2
    fatte = {(r["set"], r["id"]) for r in esegui.righe("ricerca.jsonl")}
    for nome, domande, cartella in (("v1", domande_v1(), V1), ("v2", domande_v2(), V2)):
        decisioni = {r["id"]: r["decisione"] for r in map(json.loads, (
            cartella / "piani.jsonl").read_text(encoding="utf-8").splitlines())}
        for d in domande:
            if (nome, d["id"]) in fatte:
                continue
            queries = cercate(decisioni[d["id"]], d["domanda"])
            intere = {(q, n): ordinate(progetto, q, n, settings)
                      for q, n in [(d["domanda"], 10), *((q, n) for q in queries for n in (4, 10))]}

            def dell_app(q, n, motore):
                return search_project_evidence(progetto, q, n, mode=motore)

            def senza_rinvio(q, n, motore, intere=intere):
                return intere[q, n][motore][:n]

            esegui.salva("ricerca.jsonl", {
                "set": nome, "id": d["id"], "tipo": d["tipo"], "ricerche": queries,
                "azione": [decisioni[d["id"]][k] for k in ("action", "target")],
                "con_rinvio": {m: percorsi(progetto, d["domanda"], queries, m, dell_app)
                               for m in MOTORI},
                "senza_rinvio": {m: percorsi(progetto, d["domanda"], queries, m, senza_rinvio)
                                 for m in MOTORI}})
    print("classifiche:", len(esegui.righe("ricerca.jsonl")), corrispondenza())


def corrispondenza():
    """I risultati di rag-v1 già salvati contro quelli rifatti ora: devono essere gli stessi."""
    rifatti = {r["id"]: r["con_rinvio"] for r in righe_v2("ricerca.jsonl") if r["set"] == "v1"}

    def salvati(nome):
        return [r for r in rapporto.righe(V1 / nome) if r["id"] in rifatti]

    prove = [([x["chunk_id"] for x in r["top10"]], rifatti[r["id"]][r["configurazione"]][
        "originale"]) for r in salvati("ricerca.jsonl")]
    prove += [([x["chunk_id"] for x in r["contesti"]], rifatti[r["id"]][r["configurazione"]]["app"])
              for r in salvati("risposte.jsonl")]
    diverse = sum(a != b for a, b in prove)
    if diverse:
        raise SystemExit(f"{diverse} classifiche di rag-v1 su {len(prove)} non corrispondono")
    return f"rag-v1 già salvato: {len(prove)} classifiche su {len(prove)} corrispondono"


def righe_v2(nome):
    return rapporto.righe(V2 / nome)


# -------------------------------------------------------------------------------------- tabelle

def esiti(rinvio):
    """{(set, percorso, motore): {domanda: misure}}, con le etichette di rilevanza di rag-v1."""
    riferimenti = json.loads((V1 / "rilevanti.json").read_text(encoding="utf-8"))
    fuori = {}
    for r in righe_v2("ricerca.jsonl"):
        for motore, liste in r[rinvio].items():
            for percorso, ids in liste.items():
                fuori.setdefault((r["set"], percorso, motore), {})[r["id"]] = misure.esito(
                    [misure.rango(set(f["frammenti"]), ids) for f in riferimenti[r["id"]]])
    return fuori


def differenza(a, b, m):
    d, basso, alto = misure.bootstrap([a[q][m] - b[q][m] for q in sorted(a)])
    num = rapporto.num
    return [num(d, True), f"[{num(basso, True)}; {num(alto, True)}]",
            "sì" if basso > 0 or alto < 0 else "no"]


def gruppo(per, tipi, sigla, coda):
    """Le tabelle chieste, sulle classifiche `per`."""
    def valori(chiave, quali=None):
        return [rapporto.num(misure.media(e[m] for q, e in per[chiave].items()
                                          if quali is None or q in quali)) for m in MISURE]

    esito = ["Differenza", "IC 95%", "Esclude lo zero"]
    fuori = {"generale": rapporto.tabella(
        f"Domande v1 e v2 per motore, con e senza riscrittura (n = 35){coda}", f"{sigla}-generale",
        ["Motore", "Ricerca", "Domande", *MISURE],
        [[NOMI[m], nome, s, *valori((s, p, m))] for m in MOTORI for p, nome in PERCORSI.items()
         for s in ("v1", "v2")], testo=3)}
    for p, nome in PERCORSI.items():
        fuori[f"tipo-{p}"] = rapporto.tabella(
            f"Per tipo di domanda, {nome}{coda}", f"{sigla}-tipo-{p}",
            ["Tipo", "Motore", "Domande", *MISURE],
            [[f"{t} (n = {len(tipi[t])})", NOMI[m], s, *valori((s, p, m), tipi[t])]
             for t in rapporto.TIPI for m in MOTORI for s in ("v1", "v2")], testo=3)
        fuori[f"v2-v1-{p}"] = rapporto.tabella(
            f"Domande v2 meno domande v1, {nome}{coda}", f"{sigla}-v2-v1-{p}",
            ["Motore", "Misura", *esito],
            [[NOMI[m], x, *differenza(per["v2", p, m], per["v1", p, m], x)]
             for m in MOTORI for x in MISURE], testo=2)
        fuori[f"coppie-{p}"] = rapporto.tabella(
            f"Differenze tra motori sulle domande v2, {nome}{coda}", f"{sigla}-coppie-{p}",
            ["Coppia", "Misura", *esito],
            [[f"{NOMI[b]} - {NOMI[a]}", x, *differenza(per["v2", p, b], per["v2", p, a], x)]
             for a, b in combinations(MOTORI, 2) for x in MISURE], testo=2)
    fuori["denso-bm25-v1"] = rapporto.tabella(
        f"Denso meno BM25 sulle domande v1{coda}", f"{sigla}-denso-bm25-v1",
        ["Ricerca", "Misura", *esito],
        [[nome, x, *differenza(per["v1", p, "denso"], per["v1", p, "bm25"], x)]
         for p, nome in PERCORSI.items() for x in MISURE], testo=2)
    return fuori


def controllo(per):
    return rapporto.tabella(
        "Controllo: ricerche del router con la stessa profondità della domanda originale",
        "v2-controllo", ["Motore", "Domande", *MISURE],
        [[NOMI[m], s, *(rapporto.num(misure.media(e[x] for e in per[s, "controllo", m].values()))
                        for x in MISURE)] for m in MOTORI for s in ("v1", "v2")], testo=2)


def cinque(per):
    """Le domande in cui il BM25 perde di più da v1 a v2, senza riscrittura: calo di 1/posizione;
    a parità il calo con la riscrittura, poi l'ordine del set."""
    def calo(p, q):
        return per["v1", p, "bm25"][q]["MRR"] - per["v2", p, "bm25"][q]["MRR"]

    def posizione(s, p, m, q):
        valore = per[s, p, m][q]["MRR"]
        return str(round(1 / valore)) if valore else "oltre 10"

    ordine = sorted(per["v1", "originale", "bm25"],
                    key=lambda q: (-calo("originale", q), -calo("app", q), q))
    return ordine, rapporto.tabella(
        "Le cinque domande in cui il BM25 perde di più, posizione senza riscrittura", "v2-cinque",
        ["Domanda", "BM25 v1", "BM25 v2", "Denso v1", "Denso v2", "Ibrido v1", "Ibrido v2"],
        [[q, *(posizione(s, "originale", m, q) for m in MOTORI for s in ("v1", "v2"))]
         for q in ordine[:5]])


def scrivi_tabelle():
    print(corrispondenza())
    tipi = {t: {d["id"] for d in domande_v1() if d["tipo"] == t} for t in rapporto.TIPI}
    per = esiti("con_rinvio")
    pezzi = [*gruppo(per, tipi, "v2", "").values(), controllo(per), cinque(per)[1],
             *gruppo(esiti("senza_rinvio"), tipi, "v2-senza-rinvio",
                     ". Secondaria: senza rinvio dei vicini").values()]
    (esegui.QUI / "tabelle-v2.md").write_text("\n".join(m for m, _ in pezzi), encoding="utf-8")
    (esegui.QUI / "tabelle-v2.tex").write_text(
        "% Generato da naturali.py; richiede il pacchetto booktabs.\n"
        + "\n".join(t for _, t in pezzi), encoding="utf-8")


if __name__ == "__main__":
    fasi = {"piani": piani, "ricerca": ricerca}
    if len(sys.argv) == 2 and sys.argv[1] in fasi:
        esegui.controlla_set()
        asyncio.run(fasi[sys.argv[1]](esegui.ambiente()))
    elif sys.argv[1:] == ["tabelle"]:
        scrivi_tabelle()
    else:
        raise SystemExit(__doc__)
