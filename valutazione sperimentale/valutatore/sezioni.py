"""Sezioni da confrontare: i paragrafi in cui il MANUALE differisce dall'ORIGINALE.

Procedura proposta dal relatore:
1. diff fra MANUALE e ORIGINALE per trovare i paragrafi in cui è stato inserito contenuto;
2. estrazione degli stessi paragrafi, per intero, da MANUALE e GENERATO;
3. BLEU fra le due serie.

Ogni versione viene prima allineata ai paragrafi dell'ORIGINALE. Le marcature
che non sono contenuto compilato (il banner «BOZZA NON VERIFICATA» dell'app,
la scritta del gold) vengono tolte prima dell'allineamento.
"""

import difflib
import re
from dataclasses import dataclass, field

from valutatore.docx_testo import normalizza

# Riga DRAFT_NOTICE che l'app aggiunge in testa a ogni bozza esportata
# (backend/app/docx_templates.py). confronta() la toglie dal GENERATO, e dal MANUALE se
# presente, PRIMA dell'allineamento: nessun BLEU/chrF la vede mai. BLEU e chrF sui campi
# (bleu.campi) partono dai valori del report.json, dove la riga non esiste.
DRAFT_NOTICE = "BOZZA NON VERIFICATA - NON FIRMARE O INVIARE SENZA REVISIONE"
MARCATORI_APP = (r"^BOZZA NON VERIFICATA\b",)


@dataclass
class Allineamento:
    testi: list[str]                      # un testo per ogni paragrafo dell'ORIGINALE
    marcatori_tolti: list[str] = field(default_factory=list)
    anomalie: list[str] = field(default_factory=list)


def allinea(originale: list[str], versione: list[str], marcatori=()) -> Allineamento:
    """Porta la versione sui paragrafi dell'originale.

    Il writer conserva la struttura, quindi di norma l'allineamento è uno a uno.
    Paragrafi aggiunti, tolti o fusi vengono comunque gestiti e segnalati.
    """
    regole = [re.compile(m) for m in marcatori]
    tolti = [p for p in versione if any(r.search(p.strip()) for r in regole)]
    versione = [p for p in versione if not any(r.search(p.strip()) for r in regole)]
    o = [normalizza(p) for p in originale]
    v = [normalizza(p) for p in versione]
    testi = [""] * len(originale)
    anomalie: list[str] = []

    def aggiungi(j1: int, j2: int, vicino: int) -> None:
        aggiunto = "\n".join(versione[j1:j2])
        destinazione = max(vicino, 0)
        testi[destinazione] = (testi[destinazione] + "\n" + aggiunto if vicino >= 0
                               else aggiunto + "\n" + testi[destinazione])
        anomalie.append(f"{j2 - j1} paragrafi aggiunti vicino al paragrafo {destinazione}")

    sm = difflib.SequenceMatcher(None, o, v, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                testi[i1 + k] = versione[j1 + k]
        elif op == "replace":
            # Blocco di lunghezza diversa: accoppia i paragrafi più simili, in ordine.
            coppie = _accoppia(o[i1:i2], v[j1:j2])
            for a, b in coppie:
                testi[i1 + a] = versione[j1 + b]
            usati_o = {a for a, _ in coppie}
            usati_v = {b for _, b in coppie}
            tolti_o = [i1 + a for a in range(i2 - i1) if a not in usati_o and o[i1 + a]]
            if tolti_o:
                anomalie.append(f"paragrafi tolti: {tolti_o}")
            for b in range(j2 - j1):
                if b not in usati_v and v[j1 + b]:
                    precedenti = [a for a, bb in coppie if bb < b]
                    aggiungi(j1 + b, j1 + b + 1, i1 + max(precedenti) if precedenti else i1 - 1)
        elif op == "delete":
            nonvuoti = [i for i in range(i1, i2) if o[i]]
            if nonvuoti:
                anomalie.append(f"paragrafi tolti: {nonvuoti}")
        elif op == "insert":
            aggiungi(j1, j2, i1 - 1)
    return Allineamento(testi, tolti, anomalie)


def _accoppia(a: list[str], b: list[str]) -> list[tuple[int, int]]:
    """Accoppiamento monotono che massimizza la somiglianza (programmazione dinamica)."""
    n, m = len(a), len(b)
    punti = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            simile = difflib.SequenceMatcher(None, a[i], b[j]).ratio() if a[i] or b[j] else 1.0
            punti[i][j] = max(punti[i + 1][j], punti[i][j + 1], punti[i + 1][j + 1] + simile)
    coppie, i, j = [], 0, 0
    while i < n and j < m:
        simile = difflib.SequenceMatcher(None, a[i], b[j]).ratio() if a[i] or b[j] else 1.0
        if punti[i][j] == punti[i + 1][j + 1] + simile and simile > 0:
            coppie.append((i, j))
            i, j = i + 1, j + 1
        elif punti[i][j] == punti[i + 1][j]:
            i += 1
        else:
            j += 1
    return coppie


@dataclass
class Confronto:
    originale: list[str]   # testi normalizzati, uno per paragrafo dell'ORIGINALE
    manuale: list[str]
    generato: list[str]
    sezioni: list[int]     # paragrafi modificati nel MANUALE
    fuori_gold: list[int]  # paragrafi modificati solo nel GENERATO
    note: dict


def confronta(originale: list[str], manuale: list[str], generato: list[str],
              marcatori=()) -> Confronto:
    regole = tuple(marcatori) + MARCATORI_APP
    man = allinea(originale, manuale, regole)
    gen = allinea(originale, generato, regole)
    o = [normalizza(t) for t in originale]
    m = [normalizza(t) for t in man.testi]
    g = [normalizza(t) for t in gen.testi]
    sezioni = [i for i in range(len(o)) if m[i] != o[i]]
    fuori_gold = [i for i in range(len(o)) if m[i] == o[i] and g[i] != o[i]]
    note = {
        "paragrafi_originale": len(originale),
        "marcatori_tolti": {"manuale": man.marcatori_tolti, "generato": gen.marcatori_tolti},
        "anomalie": {"manuale": man.anomalie, "generato": gen.anomalie},
    }
    return Confronto(o, m, g, sezioni, fuori_gold, note)
