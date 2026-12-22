"""Attrito del dialogo nelle sessioni già salvate: solo lettura, nessuna chiamata al modello.

Per ogni run legge il dialogo dell'operatore, le revisioni della sessione, i riepiloghi del
narratore (`dialogue/*/result.json`) e le tracce del router e della guardia
(`routing/*/trace.json`). Le voci inviate dall'operatore sono quelle del copione: sono valide per
costruzione, quindi una risposta rifiutata a una domanda posta è attrito, non un errore dell'utente.

    python3 laboratorio/diagnosi_dialogo.py --esecuzioni <…/esecuzioni/serie-X> --dati <…/valutazione/X>
"""

import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean

DECISIONI = {"VALUE", "CONDITION_TRUE", "CONDITION_FALSE"}


def _json(percorso):
    return json.loads(Path(percorso).read_text(encoding="utf-8"))


def narrazioni(cartella):
    """I riepiloghi mostrati, in ordine di tempo, con le domande e lo stato delle risposte."""
    trovate = [(p.stat().st_mtime, _json(p)) for p in cartella.glob("dialogue/*/result.json")]
    return [r for _, r in sorted(trovate, key=lambda x: x[0])]


def attese(db):
    """Secondi del solo passo automatico dopo ogni risposta (il narratore)."""
    aperta, somma = None, 0.0
    for evento, ora in db.execute("SELECT event_json,created_at FROM compilation_session_revisions "
                                  "ORDER BY version"):
        azione, t = json.loads(evento)["action"], datetime.fromisoformat(ora)
        if azione == "global_dialogue_start":
            aperta = t
        elif azione == "global_dialogue_complete" and aperta:
            somma, aperta = somma + (t - aperta).total_seconds(), None
    return somma


def tracce_ordinate(cartella):
    trovate = [(p.stat().st_mtime, _json(p)) for p in cartella.glob("routing/*/trace.json")]
    return [t for _, t in sorted(trovate, key=lambda x: x[0])]


def decisi(traccia, slot):
    """Le chiavi delle domande poste a cui il router ha associato una risposta accettata."""
    if "guard" not in traccia["result"] or not traccia["attempts"]:
        return set()
    try:
        piano = json.loads(traccia["attempts"][-1].get("raw") or "{}")
    except ValueError:
        return set()
    accettati = set(traccia["result"]["guard"].get("accepted_slots") or [])
    return {slot[r["slot"]] for r in piano.get("replies") or [] if isinstance(r, dict)
            and r.get("slot") in accettati and r["slot"] in slot
            and r.get("action") in DECISIONI | {"SKIP", "UNKNOWN", "REFUSE"}}


def run(esecuzione, dati):
    turni = [t for t in _json(esecuzione / "dialogo-operatore.json") if "turno" in t]
    with sqlite3.connect(f"file:{dati / 'mapi.db'}?mode=ro", uri=True) as db:
        narratore = attese(db)
    cartella = next(p.parent for p in dati.glob("uploads/*/_global_compilations/*/*/audit.json"))
    riepiloghi, tracce = narrazioni(cartella), tracce_ordinate(cartella)
    eventi = sorted([(p.stat().st_mtime, "r", _json(p)) for p in cartella.glob(
        "dialogue/*/result.json")] + [(p.stat().st_mtime, "t", _json(p)) for p in cartella.glob(
            "routing/*/trace.json")], key=lambda x: x[0])
    poste, risposte, slot = Counter(), set(), {}
    ripetute, decise, gia_dette, per_topico = 0, 0, 0, Counter()
    for _, tipo, dato in eventi:
        if tipo == "t":
            risposte |= decisi(dato, slot)
            continue
        slot = {}
        for s in (dato.get("question") or {}).get("slots", []):
            chiave = slot[s["slot"]] = s["key"]
            if poste[chiave]:
                ripetute += 1
                per_topico[s.get("decision_type") or s["kind"]] += 1
            decise += chiave in risposte
            gia_dette += "nella richiesta iniziale" in (s.get("question") or "")
            poste[chiave] += 1
    motivi = Counter()
    for t in turni:
        testo = t["sistema"] or ""
        for _, motivo in dict.fromkeys(re.findall(
                r"Non ho applicato questa indicazione a «([^»]*)»(?:: ([^.]*))?\.", testo)):
            motivi[motivo or "senza motivo"] += 1
        if "Ho già provato a usare la risposta" in testo:
            motivi["respinta di nuovo"] += 1
    aperte = [len(m[1].split(", ")) + int(m[2] or 0) for r in riepiloghi[:1] if (m := re.search(
        r"Poi restano: (.*?)(?: e altri (\d+))?\.\n", r["message"]))]
    perse = sum("Non ho registrato questa parte" in (t["sistema"] or "") for t in turni)
    guardia = sum("guard" in t["result"] for t in tracce)
    router = sum(len(t["attempts"]) for t in tracce)
    narr = sum(r.get("http_calls") or 0 for r in riepiloghi[1:])
    return {"turni": len(turni), "domande": sum(poste.values()), "ripetute": ripetute,
            "gia_decise": decise, "gia_dette": gia_dette, "rifiutate": sum(motivi.values()),
            "parti_perse": perse, "chiamate": router + guardia + narr, "router": router,
            "guardia": guardia, "narratore": narr, "seconde_letture": len(tracce) - len(turni),
            "secondi_risposta": sum(t["secondi"] for t in turni), "secondi_narratore": narratore,
            "slot_per_messaggio": Counter(len((r.get("question") or {}).get("slots", []))
                                          for r in riepiloghi),
            "altri_temi": sum(aperte), "motivi": motivi, "topici_ripetuti": per_topico}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esecuzioni", type=Path, required=True)
    parser.add_argument("--dati", type=Path, required=True)
    argomenti = parser.parse_args()
    casi = defaultdict(list)
    for esecuzione in sorted(argomenti.esecuzioni.iterdir()):
        dati = argomenti.dati / esecuzione.name
        if (esecuzione / "stato-finale.json").is_file() and (dati / "mapi.db").is_file():
            casi[re.sub(r"-run\d+$", "", esecuzione.name)].append(run(esecuzione, dati))
    print("| Caso | Run | Turni | Domande poste | Altri temi aperti al primo messaggio | Ripetute | "
          "Già decise | Risposte valide rifiutate | Messaggi con parti perse | LLM per turno | "
          "Attesa per turno (s) |")
    print("|" + "---|" * 11)
    tutte = [r for righe in casi.values() for r in righe]
    for nome, righe in [*sorted(casi.items()), ("**Media**", tutte)]:
        turni = sum(r["turni"] for r in righe)
        attesa = sum(r["secondi_risposta"] + r["secondi_narratore"] for r in righe)
        print(f"| {nome} | {len(righe)} | {turni / len(righe):.1f} | " + " | ".join(
            f"{mean(r[k] for r in righe):.1f}" for k in (
                "domande", "altri_temi", "ripetute", "gia_decise", "rifiutate", "parti_perse"))
            + f" | {sum(r['chiamate'] for r in righe) / turni:.1f} | {attesa / turni:.1f} |")
    print()
    for k in ("router", "seconde_letture", "gia_dette", "guardia", "narratore", "secondi_risposta",
              "secondi_narratore"):
        print(k, round(sum(r[k] for r in tutte), 1))
    print("motivi dei rifiuti", dict(sum((r["motivi"] for r in tutte), Counter())))
    print("domande ripetute per tipo", dict(sum((r["topici_ripetuti"] for r in tutte), Counter())))
    print("domande per messaggio", dict(sum((r["slot_per_messaggio"] for r in tutte), Counter())))


if __name__ == "__main__":
    main()
