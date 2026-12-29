"""Analisi post-hoc, scritta DOPO aver visto i numeri: non sostituisce la misura principale.

Quanto pesa l'ultimo passo dell'app, che manda in coda i frammenti adiacenti a uno già scelto?
Stesse domande, stesso indice e stesse etichette, sulle classifiche prima di quel passo.

    RAG_APP=<repository con i dati> python sensibilita.py     # scrive sensibilita.md e .tex
"""

import json

import esegui
import misure
import rapporto


def classifiche(progetto, domanda, settings):
    from app.repository import rank_project_evidence
    from app.retrieval import reciprocal_rank_fusion
    from app.retrieval_documents import document_evidence
    from app.vector_retrieval import run_vector_search

    parole = rank_project_evidence(progetto, domanda, misure.PROFONDITA)
    densa = [document_evidence(d) for d in run_vector_search(
        settings, progetto, domanda, misure.PROFONDITA, ranking=True)]
    return {"bm25": parole, "denso": densa, "ibrido": reciprocal_rank_fusion([parole, densa])}


def main():
    esegui.controlla_set()
    esegui.ambiente()
    from app.retrieval_settings import resolve_settings

    progetto, settings = esegui.leggi("indice.json")["progetto"], resolve_settings()
    riferimenti = esegui.leggi("rilevanti.json")
    con_passo = rapporto.esiti(esegui.USCITA)
    senza = {c: {} for c in rapporto.CONFIGURAZIONI}
    for d in esegui.domande():
        if d["fonti"]:
            for c, trovati in classifiche(progetto, d["domanda"], settings).items():
                ids = [t["chunk_id"] for t in trovati]
                senza[c][d["id"]] = misure.esito([misure.rango(set(f["frammenti"]), ids)
                                                  for f in riferimenti[d["id"]]])
    pezzi = [rapporto.tabella(
        "Post-hoc: recupero senza il rinvio dei frammenti adiacenti (n = 35)", "rag-posthoc",
        ["Configurazione", *rapporto.MISURE],
        [[rapporto.NOMI[c], *(rapporto.num(misure.media(e[m] for e in senza[c].values()))
                              for m in rapporto.MISURE)] for c in senza])]
    corpo = []
    for m in rapporto.MISURE:
        altra = misure.migliore({c: list(senza[c].values()) for c in senza}, m, ("bm25", "denso"))
        d, basso, alto = misure.bootstrap([senza["ibrido"][q][m] - senza[altra][q][m]
                                           for q in senza["ibrido"]])
        corpo.append([m, rapporto.NOMI[altra], rapporto.num(d, True),
                      f"[{rapporto.num(basso, True)}; {rapporto.num(alto, True)}]"])
    pezzi.append(rapporto.tabella(
        "Post-hoc: ibrido meno la migliore delle altre due", "rag-posthoc-bootstrap",
        ["Misura", "Confronto con", "Differenza", "IC 95%"], corpo))
    persi = {c: [q for q in senza[c] if senza[c][q]["recall@10"] > con_passo[c][q]["recall@10"]]
             for c in senza}
    guadagnati = {c: [q for q in senza[c]
                      if senza[c][q]["recall@10"] < con_passo[c][q]["recall@10"]] for c in senza}
    testo = "\n".join(p[0] for p in pezzi)
    (esegui.QUI / "sensibilita.md").write_text(testo, encoding="utf-8")
    (esegui.QUI / "sensibilita.tex").write_text("\n".join(p[1] for p in pezzi), encoding="utf-8")
    print(testo, "\nnei primi dieci solo senza il passo:", json.dumps(persi),
          "\nnei primi dieci solo con il passo:", json.dumps(guadagnati))


if __name__ == "__main__":
    main()
