"""Il dialogo di un'esecuzione confrontato con il copione del caso.

Il protocollo vuole che l'operatore invii la richiesta iniziale e poi risponda
solo con la voce del copione pertinente, copiata così com'è. I messaggi
dell'utente si riconoscono quindi per testo, senza interpretazione:

- richiesta iniziale, una delle risposte, un chiarimento, la richiesta di export;
- più voci nello stesso messaggio (ammesso se il sistema chiede più argomenti
  insieme, va registrato);
- tutto il resto è fuori copione e va segnalato.

Gli argomenti coperti sono quelli per cui la risposta è stata inviata: per
protocollo l'operatore risponde solo a ciò che il sistema chiede.
"""

import re
from collections import Counter

_SEPARATORI = re.compile(r"[\s.,;:!?\-–—]+")


def _norm(testo: str) -> str:
    return " ".join((testo or "").split())


def voci(copione: dict, richiesta_iniziale: str) -> list[dict]:
    """Le voci riconoscibili del copione: (id, categoria, testo)."""
    elenco = [{"id": "richiesta_iniziale", "categoria": "iniziale",
               "testo": _norm(richiesta_iniziale)}]
    elenco += [{"id": a["id"], "categoria": "risposta", "testo": _norm(a["answer"])}
               for a in copione.get("answers", [])]
    elenco += [{"id": c["id"], "categoria": "chiarimento", "testo": _norm(c["answer"])}
               for c in copione.get("clarifications", [])]
    if copione.get("export"):
        elenco.append({"id": copione["export"].get("id", "export"), "categoria": "export",
                       "testo": _norm(copione["export"]["answer"])})
    return elenco


def riconosci(messaggio: str, elenco: list[dict]) -> tuple[list[str], str]:
    """Voci contenute nel messaggio e testo che avanza dopo averle tolte."""
    resto, trovate = _norm(messaggio), []
    for voce in sorted(elenco, key=lambda v: -len(v["testo"])):
        if voce["testo"] and voce["testo"] in resto:
            trovate.append(voce["id"])
            resto = resto.replace(voce["testo"], " ")
    return trovate, _SEPARATORI.sub(" ", resto).strip()


def analizza(turni: list[dict], copione: dict, richiesta_iniziale: str) -> dict:
    elenco = voci(copione, richiesta_iniziale)
    categoria = {v["id"]: v["categoria"] for v in elenco}
    risposte = [v["id"] for v in elenco if v["categoria"] == "risposta"]
    inviate: Counter = Counter()
    righe, fuori, concatenati = [], [], []
    for i, turno in enumerate(turni, start=1):
        trovate, resto = riconosci(turno.get("domanda") or "", elenco)
        inviate.update(trovate)
        if len(trovate) > 1:
            concatenati.append(i)
        if resto:
            fuori.append({"turno": i, "testo": resto[:300]})
        righe.append({"turno": i, "voci": trovate, "fuori_copione": resto[:300],
                      "token": turno.get("token"), "esito": turno.get("esito")})
    primo = righe[0]["voci"] if righe else []
    return {
        "turni": len(turni),
        "richiesta_iniziale": ("assente" if not righe else
                               "esatta" if primo == ["richiesta_iniziale"]
                               and not righe[0]["fuori_copione"] else "diversa"),
        "argomenti_coperti": [a for a in risposte if inviate[a]],
        "argomenti_mancanti": [a for a in risposte if not inviate[a]],
        "chiarimenti": sorted(v for v in inviate if categoria[v] == "chiarimento"),
        "export_richiesto": any(categoria[v] == "export" for v in inviate),
        "ripetizioni": sorted(v for v, n in inviate.items() if n > 1),
        "messaggi_con_piu_voci": concatenati,
        "fuori_copione": fuori,
        "token_turni": sum(t.get("token") or 0 for t in turni) or None,
        "esiti_generazione": dict(Counter(t.get("esito") for t in turni)),
        "dettaglio": righe,
    }


def trascrizione(turni: list[dict], analisi: dict) -> str:
    """Il dialogo leggibile, con la voce del copione riconosciuta per ogni messaggio."""
    righe = ["# Dialogo", ""]
    for turno, d in zip(turni, analisi["dettaglio"], strict=True):
        etichetta = ", ".join(d["voci"]) or "fuori copione"
        if d["voci"] and d["fuori_copione"]:
            etichetta += " + testo fuori copione"
        righe += [f"## Turno {d['turno']} — {turno.get('creato', '')}", "",
                  f"**Utente** ({etichetta})", "", _norm(turno.get("domanda") or ""), "",
                  "**Sistema**", "", (turno.get("risposta") or "").strip(), ""]
    return "\n".join(righe) + "\n"
