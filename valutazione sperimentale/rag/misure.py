"""Misure di recupero della chat RAG: funzioni pure, senza app né rete.

Regole di `rag-v1/LEGGIMI.md` (congelato il 18/12/2026). Dove il testo lascia una scelta, la
scelta è scritta qui e nel README, prima delle run.
"""

import random
import re
from collections import Counter

K = (1, 3, 5, 10)
PROFONDITA = 10
SOGLIA = 0.8
RICAMPIONAMENTI = 10_000
SEME = 20261229


def norma(testo):
    """Spazi normalizzati e senza asterischi del Markdown, come in `domande.py`."""
    return re.sub(r"\s+", " ", testo.replace("*", "")).strip()


def parole(testo):
    return re.findall(r"\w+", norma(testo).casefold())


def quota(passaggio, testo):
    """Parte dei token del passaggio (contati con le ripetizioni) presente nel testo."""
    attesi = Counter(parole(passaggio))
    return sum((attesi & Counter(parole(testo))).values()) / max(1, sum(attesi.values()))


def rilevanti(fonte, frammenti):
    """(id dei frammenti rilevanti, regola) per un passaggio di riferimento.

    Rilevante è ogni frammento che contiene il passaggio. Se nessun frammento del documento di
    riferimento lo contiene intero, perché l'estrazione l'ha spezzato, valgono i frammenti di
    quel documento con almeno l'80% dei suoi token."""
    cercato = norma(fonte["passaggio"])
    interi = {f["chunk_id"] for f in frammenti if cercato in norma(f["content"])}
    suoi = [f for f in frammenti if f["source_name"] == fonte["file"]]
    if any(f["chunk_id"] in interi for f in suoi):
        return interi, "letterale"
    parziali = {f["chunk_id"] for f in suoi if quota(fonte["passaggio"], f["content"]) >= SOGLIA}
    return interi | parziali, "80%" if parziali else "nessuno"


def rango(ids, classifica):
    """Posizione, da 1, del primo frammento rilevante nei primi dieci; None se non c'è."""
    return next((n for n, c in enumerate(classifica[:PROFONDITA], 1) if c in ids), None)


def esito(ranghi):
    """Una domanda è recuperata quando lo sono tutti i suoi passaggi: conta il più lontano."""
    trovata = max(ranghi) if ranghi and None not in ranghi else None
    return {**{f"recall@{k}": float(trovata is not None and trovata <= k) for k in K},
            "MRR": 1 / trovata if trovata else 0.0,
            **{f"passaggi@{k}": sum(r is not None and r <= k for r in ranghi) / len(ranghi)
               for k in K}}


def media(valori):
    valori = list(valori)
    return sum(valori) / len(valori) if valori else float("nan")


def bootstrap(differenze, n=RICAMPIONAMENTI, seme=SEME):
    """(media, estremo inferiore, estremo superiore) al 95%: percentili delle medie di domande
    ricampionate con reinserimento. Le differenze sono appaiate per domanda."""
    caso, quante = random.Random(seme), len(differenze)
    medie = sorted(sum(caso.choices(differenze, k=quante)) / quante for _ in range(n))
    return media(differenze), medie[int(0.025 * n)], medie[int(0.975 * n) - 1]


def migliore(per_config, misura, altre):
    """La configurazione con il valore più alto; a parità quella con MRR più alto, poi la prima."""
    return max(altre, key=lambda c: (media(e[misura] for e in per_config[c]),
                                     media(e["MRR"] for e in per_config[c]),
                                     -altre.index(c)))
