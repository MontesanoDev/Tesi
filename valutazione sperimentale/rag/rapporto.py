"""Tabelle della valutazione RAG, in Markdown e LaTeX, dai file salvati da `esegui.py`.

    python rapporto.py <cartella delle uscite>     # scrive tabelle.md e tabelle.tex qui accanto

Le quattro domande senza risposta si leggono da `senza-risposta.json` (giudizio sul testo).
"""

import json
import sys
from pathlib import Path

import misure

CONFIGURAZIONI = ("bm25", "denso", "ibrido")
NOMI = {"bm25": "BM25", "denso": "Denso", "ibrido": "Ibrido"}
TIPI = ("esatta", "descrittiva", "multi-fonte")
MISURE = (*(f"recall@{k}" for k in misure.K), "MRR")
PASSAGGI = tuple(f"passaggi@{k}" for k in misure.K)
RAGAS = {"faithfulness": "Faithfulness", "answer_relevancy": "Answer relevancy",
         "context_precision": "Context precision", "context_recall": "Context recall"}


def righe(percorso):
    return [json.loads(r) for r in percorso.read_text(encoding="utf-8").splitlines()] \
        if percorso.exists() else []


def num(x, segno=False):
    return "n.d." if x != x else f"{x:{'+' if segno else ''}.3f}".replace(".", ",")


def tabella(titolo, etichetta, testa, corpo, testo=None):
    # Le prime colonne di testo a sinistra, i numeri a destra.
    testo = testo or (2 if testa[1] in {"Configurazione", "Confronto con"} else 1)
    destra = len(testa) - testo
    md = [f"**{titolo}**", "", "| " + " | ".join(testa) + " |",
          "|" + "|".join(["---"] * testo + ["---:"] * destra) + "|",
          *("| " + " | ".join(r) + " |" for r in corpo), ""]
    def pulisci(t):
        return t.replace("%", r"\%").replace("_", r"\_").replace("**", "")
    stretta = [r"  \small\setlength{\tabcolsep}{4pt}"] if len(testa) > 7 else []
    tex = [r"\begin{table}[htbp]", r"  \centering", *stretta, f"  \\caption{{{pulisci(titolo)}}}",
           f"  \\label{{tab:{etichetta}}}", f"  \\begin{{tabular}}{{{'l' * testo}{'r' * destra}}}",
           r"    \toprule", "    " + " & ".join(map(pulisci, testa)) + r" \\", r"    \midrule",
           *("    " + " & ".join(map(pulisci, r)) + r" \\" for r in corpo),
           r"    \bottomrule", r"  \end{tabular}", r"\end{table}", ""]
    return "\n".join(md), "\n".join(tex)


def esiti(uscita):
    """{configurazione: {domanda: misure}} sulle sole domande con una risposta nel corpus."""
    riferimenti = json.loads((uscita / "rilevanti.json").read_text(encoding="utf-8"))
    return {c: {r["id"]: misure.esito([
        misure.rango(set(f["frammenti"]), [x["chunk_id"] for x in r["top10"]])
        for f in riferimenti[r["id"]]])
        for r in righe(uscita / "ricerca.jsonl")
        if r["configurazione"] == c and riferimenti[r["id"]]} for c in CONFIGURAZIONI}


def tutte(uscita):
    per = esiti(uscita)
    risposte = righe(uscita / "risposte.jsonl")
    tipo = {r["id"]: r["tipo"] for r in risposte}
    domande = sorted(per["bm25"])
    assert all(sorted(per[c]) == domande for c in CONFIGURAZIONI)

    def riga(c, quali, campi):
        return [num(misure.media(per[c][d][m] for d in quali)) for m in campi]

    fuori = [tabella(
        f"Recupero, tutte le domande con risposta (n = {len(domande)})", "rag-generale",
        ["Configurazione", *MISURE],
        [[NOMI[c], *riga(c, domande, MISURE)] for c in CONFIGURAZIONI])]
    corpo = []
    for t in TIPI:
        quali = [d for d in domande if tipo[d] == t]
        corpo += [[f"{t} (n = {len(quali)})", NOMI[c], *riga(c, quali, MISURE)]
                  for c in CONFIGURAZIONI]
    fuori.append(tabella("Recupero per tipo di domanda", "rag-tipo",
                         ["Tipo", "Configurazione", *MISURE], corpo))
    fuori.append(tabella(
        "Recall per passaggio di riferimento", "rag-passaggi",
        ["Configurazione", *(f"@{k}" for k in misure.K)],
        [[NOMI[c], *riga(c, domande, PASSAGGI)] for c in CONFIGURAZIONI]))
    corpo = []
    for m in MISURE:
        altra = misure.migliore({c: list(per[c].values()) for c in per}, m, ("bm25", "denso"))
        d, basso, alto = misure.bootstrap([per["ibrido"][q][m] - per[altra][q][m]
                                           for q in domande])
        corpo.append([m, NOMI[altra], num(d, True), f"[{num(basso, True)}; {num(alto, True)}]",
                      "sì" if basso > 0 or alto < 0 else "no"])
    fuori.append(tabella(
        "Ibrido meno la migliore delle altre due (bootstrap appaiato, 10.000 ricampionamenti)",
        "rag-bootstrap", ["Misura", "Confronto con", "Differenza", "IC 95%", "Esclude lo zero"],
        corpo))
    giudizi = uscita / "senza-risposta.json"
    if giudizi.exists():
        letti = json.loads(giudizi.read_text(encoding="utf-8"))
        fuori.append(tabella(
            "Domande senza risposta nel corpus (n = 4)", "rag-senza-risposta",
            ["Configurazione", "Dichiara che manca", "Inventa"],
            [[NOMI[c], *(str(sum(g["configurazione"] == c and g["esito"] == e for g in letti))
                         for e in ("dichiara", "inventa"))] for c in CONFIGURAZIONI]))
    ragas = righe(uscita / "ragas.jsonl")
    if ragas:
        def valori(c, m):
            return [r["valore"] for r in ragas if r["configurazione"] == c and r["metrica"] == m
                    and r["valore"] is not None]
        fuori.append(tabella(
            "RAGAS, giudice DeepSeek (misura secondaria)", "rag-ragas",
            ["Configurazione", *RAGAS.values(), "Valori mancanti"],
            [[NOMI[c], *(num(misure.media(valori(c, m))) for m in RAGAS),
              str(sum(r["valore"] is None for r in ragas if r["configurazione"] == c))]
             for c in CONFIGURAZIONI]))
    ricerche = righe(uscita / "ricerca.jsonl")
    fuori.append(tabella(
        "Tempi e token medi per domanda", "rag-costi",
        ["Configurazione", "Ricerca (s)", "Risposta (s)", "Token in ingresso", "Token in uscita"],
        [[NOMI[c],
          num(misure.media(r["secondi"] for r in ricerche if r["configurazione"] == c)),
          num(misure.media(r["secondi"] for r in risposte if r["configurazione"] == c)),
          *(f"{misure.media(r[k] for r in risposte if r['configurazione'] == c):.0f}"
            for k in ("input", "output"))] for c in CONFIGURAZIONI]))
    return fuori


if __name__ == "__main__":
    qui = Path(__file__).resolve().parent
    pezzi = tutte(Path(sys.argv[1]))
    (qui / "tabelle.md").write_text("\n".join(m for m, _ in pezzi), encoding="utf-8")
    (qui / "tabelle.tex").write_text(
        "% Generato da rapporto.py; richiede il pacchetto booktabs.\n"
        + "\n".join(t for _, t in pezzi), encoding="utf-8")
    print((qui / "tabelle.md").read_text(encoding="utf-8"))
