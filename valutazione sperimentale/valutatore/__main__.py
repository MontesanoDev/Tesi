"""Riga di comando del valutatore.

Comandi:
    valuta   BLEU/chrF sulle sezioni e precision/recall/F1 per campo, un solo riepilogo
    bleu     solo BLEU e chrF
    campi    solo precision, recall e F1

Esempi, dalla cartella «valutazione sperimentale»:

    uv run python -m valutatore valuta --caso casi/minervino-v1.json \
        --dati /home/montesano/tesi-valutazione-20261111/backend/data [--sessione ID]
    uv run python -m valutatore bleu --caso casi/minervino-v1.json --generato bozza.docx

Con --dati e senza --sessione vengono valutate tutte le bozze esportate sullo
stesso modulo del caso; --sessione si può ripetere (una serie di esecuzioni).
Con --dati si analizza anche il dialogo rispetto al copione del caso.
Con --generato si valuta un DOCX; per le metriche per campo serve il suo
report.json (--report, o accanto al DOCX).
I risultati vanno in esecuzioni/<data>-<etichetta>/.
"""

import argparse
import csv
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

from valutatore import bleu, campi, dialogo, protocollo
from valutatore.caso import CasoNonValido, carica, carica_equivalenze, sha256
from valutatore.docx_testo import paragrafi
from valutatore.sessioni import Esecuzione, da_cartella_dati
from valutatore.sezioni import confronta

CARTELLA = Path(__file__).resolve().parents[1]


def _fmt(valore, cifre=1) -> str:
    return "–" if valore is None else f"{valore:.{cifre}f}"


def _token(metadati: dict) -> str:
    totale = ((metadati.get("consumi") or {}).get("token") or {}).get("totale")
    return f"{totale:,}".replace(",", ".") if totale else "–"


def _secondi_ai(metadati: dict):
    return ((metadati.get("consumi") or {}).get("secondi") or {}).get("ai")


def _scrivi_csv(percorso: Path, righe: list[dict], intestazione: list[str]) -> None:
    with percorso.open("w", newline="", encoding="utf-8") as uscita:
        scrittore = csv.DictWriter(uscita, fieldnames=intestazione, extrasaction="ignore")
        scrittore.writeheader()
        scrittore.writerows(righe)


def _intestazione(caso, metriche: set[str]) -> list[str]:
    nomi = " e ".join(n for k, n in (("bleu", "BLEU/chrF"), ("campi", "precision/recall/F1"))
                      if k in metriche)
    return [f"# Valutazione {nomi} — caso {caso.id}", "",
            f"Generato il {datetime.now().strftime('%d/%m/%Y %H:%M')}. "
            f"Hash ORIGINALE `{caso.sha_originale[:16]}…`.", ""]


def _sezione_bleu(righe) -> list[str]:
    primo = righe[0][1]["bleu"]
    s = primo["sezioni"]
    testo = [
        "## BLEU e chrF sulle sezioni", "",
        f"Sezioni: **{s['paragrafi']}** paragrafi in cui il MANUALE differisce dall'ORIGINALE. "
        f"Baseline del modulo vuoto: BLEU {_fmt(s['originale_baseline']['bleu'])}, "
        f"chrF {_fmt(s['originale_baseline']['chrf'])}. Guadagno: quota della distanza fra "
        "modulo vuoto e MANUALE coperta dalla bozza (0 nessun contributo, 1 identica). "
        "«Fuori gold»: paragrafi modificati dove il MANUALE non scrive nulla.", "",
        "| Esecuzione | Esportata | Profilo | Modello | Identiche | BLEU | Guadagno BLEU "
        "| chrF | Guadagno chrF | Fuori gold | BLEU estesa | Token | Secondi AI |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for e, r in righe:
        m, b = e.metadati, r["bleu"]
        sez, est = b["sezioni"], b["estesa"]
        testo.append(
            f"| {e.nome} | {(m.get('esportata') or '')[:16].replace('T', ' ')} "
            f"| {m.get('profilo') or '–'} | {m.get('modello') or '–'} "
            f"| {b['sezioni_identiche']}/{sez['paragrafi']} "
            f"| {_fmt(sez['generato']['bleu'])} | {_fmt(sez['guadagno']['bleu'], 2)} "
            f"| {_fmt(sez['generato']['chrf'])} | {_fmt(sez['guadagno']['chrf'], 2)} "
            f"| {b['paragrafi_fuori_gold']} | {_fmt(est['generato']['bleu'])} "
            f"| {_token(m)} | {_fmt(_secondi_ai(m), 0)} |")
    testo += ["", f"BLEU `{primo['metodo']['bleu']}`; chrF `{primo['metodo']['chrf']}`; "
              f"{primo['metodo']['normalizzazione']}.", ""]
    anomalie = [(e.nome, r["bleu"]["note"]["anomalie"]["generato"]) for e, r in righe
                if r["bleu"]["note"]["anomalie"]["generato"]]
    if anomalie:
        testo += ["Anomalie di struttura:"] + \
            [f"- {nome}: {'; '.join(voci)}" for nome, voci in anomalie] + [""]
    return testo


def _sezione_campi(righe) -> list[str]:
    valutate = [(e, r["campi"]) for e, r in righe if "campi" in r]
    testo = [
        "## Precision, recall e F1 per campo", "",
        "Confronto sui valori verificati del report.json, con le equivalenze dichiarate dal "
        "gold (titoli, date, provincia, punteggiatura nei testi USER); le maiuscole contano. "
        "Un valore errato conta "
        "come FP e come FN; le destinazioni vuote nel gold e nella bozza non entrano nel "
        "calcolo. «Indebiti»: valori scritti dove il gold vuole vuoto.", "",
        "| Esecuzione | Corretti | Errati | di cui solo maiuscole | Mancanti | Indebiti "
        "| Precision | Recall | F1 | F1 rigoroso | F1 testo | F1 preferenze | F1 checkbox |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for e, c in valutate:
        q, t = c["con_equivalenze"], c["per"]["tipo"]
        es, ind = c["esiti"], c["inserimenti_indebiti"]

        def f1(tipo, t=t):  # un caso può non avere preferenze o checkbox
            return (t.get(tipo) or {}).get("f1")
        testo.append(
            f"| {e.nome} | {es['corretto']} | {es['errato']} | {c['errati_solo_maiuscole']} "
            f"| {es['mancante']} "
            f"| {ind['scritti']}/{ind['su_destinazioni_da_lasciare_vuote']} "
            f"| {_fmt(q['precision'], 3)} | {_fmt(q['recall'], 3)} | {_fmt(q['f1'], 3)} "
            f"| {_fmt(c['rigoroso']['f1'], 3)} | {_fmt(f1('testo'), 3)} "
            f"| {_fmt(f1('preferenze'), 3)} | {_fmt(f1('checkbox'), 3)} |")
    saltate = [(e.nome, r["campi_errore"]) for e, r in righe if "campi_errore" in r]
    if saltate:
        testo += ["", "Non valutate per campo:"] + [f"- {n}: {m}" for n, m in saltate]
    return testo + [""]


def _sezione_protocollo(righe) -> list[str]:
    valutate = [(e, r["protocollo"]) for e, r in righe if "protocollo" in r]
    if not valutate:
        return []
    chiavi = [g[3] for g in protocollo.GRUPPI if g[3] in valutate[0][1]["misure"]]
    nomi = {g[3]: g[4] for g in protocollo.GRUPPI}
    testo = [
        "## Misure separate del protocollo", "",
        "Riusciti sul totale: valore giusto per le destinazioni da compilare, vuoto rispettato "
        "per quelle da lasciare vuote. Errori critici automatici: valori in rami esclusi, "
        "preferenze o checkbox non richiesti, firma compilata, altri testi dove andava il "
        "vuoto. Gli altri errori critici del protocollo si giudicano a mano su revisione.csv.",
        "", "| Esecuzione | " + " | ".join(nomi[k] for k in chiavi) + " | Errori critici auto |",
        "|---|" + "---|" * (len(chiavi) + 1),
    ]
    for e, p in valutate:
        m = p["misure"]
        celle = [f"{m[k]['riusciti']}/{m[k]['totale']}" for k in chiavi]
        testo.append(f"| {e.nome} | " + " | ".join(celle)
                     + f" | {p['errori_critici']['totale_automatici']} |")
    return testo + [""]


def _sezione_dialogo(righe) -> list[str]:
    valutate = [(e, r["dialogo"]) for e, r in righe if "dialogo" in r]
    if not valutate:
        return []
    testo = [
        "## Dialogo rispetto al copione", "",
        "Argomenti coperti: risposte del copione effettivamente inviate, cioè chieste dal "
        "sistema. «Fuori copione»: messaggi o parti di messaggio che non sono voci del "
        "copione (per protocollo dovrebbero essere zero).", "",
        "| Esecuzione | Turni | Richiesta iniziale | Argomenti coperti | Mancanti "
        "| Chiarimenti | Export chiesto | Più voci in un messaggio | Ripetizioni "
        "| Fuori copione |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for e, d in valutate:
        totale = len(d["argomenti_coperti"]) + len(d["argomenti_mancanti"])
        testo.append(
            f"| {e.nome} | {d['turni']} | {d['richiesta_iniziale']} "
            f"| {len(d['argomenti_coperti'])}/{totale} "
            f"| {', '.join(d['argomenti_mancanti']) or '–'} "
            f"| {', '.join(d['chiarimenti']) or '–'} | {'sì' if d['export_richiesto'] else 'no'} "
            f"| {len(d['messaggi_con_piu_voci'])} | {', '.join(d['ripetizioni']) or '–'} "
            f"| {len(d['fuori_copione'])} |")
    return testo + [""]


SERIE = ("bleu", "guadagno_bleu", "chrf", "precision", "recall", "f1", "f1_rigoroso",
         "f1_testo", "f1_preferenze", "f1_checkbox", "indebiti", "errori_critici_auto",
         "argomenti_coperti", "token_totali", "token_analisi", "token_dialogo", "token_chat",
         "secondi_totali", "secondi_ai", "secondi_operatore")
CONSUMI = {"token_totali", "token_analisi", "token_dialogo", "token_chat", "secondi_totali",
           "secondi_ai", "secondi_operatore"}


def statistiche_serie(tabella: list[dict]) -> list[dict]:
    """Media, deviazione standard campionaria, minimo e massimo per ogni misura numerica."""
    risultato = []
    for misura in SERIE:
        valori = [r[misura] for r in tabella if isinstance(r.get(misura), int | float)]
        if not valori:
            continue
        risultato.append({
            "misura": misura, "n": len(valori), "media": round(statistics.fmean(valori), 4),
            "dev_std": round(statistics.stdev(valori), 4) if len(valori) > 1 else None,
            "min": min(valori), "max": max(valori)})
    return risultato


def _sezione_serie(statistiche: list[dict], esecuzioni: int) -> list[str]:
    testo = [f"## Serie di {esecuzioni} esecuzioni", "",
             "Deviazione standard campionaria (n−1). Con tre esecuzioni descrive la "
             "variabilità osservata, non è una stima affidabile di quella del sistema.", "",
             "| Misura | n | Media | Dev. std | Min | Max |", "|---|---|---|---|---|---|"]
    for s in statistiche:
        cifre = 0 if s["misura"] in CONSUMI else 3
        testo.append(f"| {s['misura']} | {s['n']} | {_fmt(s['media'], cifre)} "
                     f"| {_fmt(s['dev_std'], cifre)} | {_fmt(s['min'], cifre)} "
                     f"| {_fmt(s['max'], cifre)} |")
    return testo + [""]


def _tabella(righe) -> list[dict]:
    tabella = []
    for e, r in righe:
        m = e.metadati
        riga = {"esecuzione": e.nome, "sessione": m.get("sessione"),
                "esportata": m.get("esportata"), "profilo": m.get("profilo"),
                "modello": m.get("modello")}
        if c := m.get("consumi"):
            riga |= {"token_totali": c["token"]["totale"], "token_analisi": c["token"]["analisi"],
                     "token_dialogo": c["token"]["dialogo"], "token_chat": c["token"]["chat"],
                     **{f"token_{k}": v
                        for k, v in c["token"]["dettaglio_analisi_dialogo"].items()},
                     "token_completi": c["token"]["completi"],
                     "chiamate_analisi": c["chiamate"]["analisi"],
                     "chiamate_dialogo": c["chiamate"]["dialogo"],
                     "turni_chat": c["chiamate"]["turni_chat"],
                     "secondi_totali": c["secondi"]["totale"],
                     "secondi_analisi": c["secondi"]["analisi"],
                     "secondi_ai": c["secondi"]["ai"],
                     "secondi_operatore": c["secondi"]["operatore"]}
        if "bleu" in r:
            s = r["bleu"]["sezioni"]
            riga |= {"sezioni": s["paragrafi"],
                     "sezioni_identiche": r["bleu"]["sezioni_identiche"],
                     "bleu": s["generato"]["bleu"],
                     "bleu_baseline": s["originale_baseline"]["bleu"],
                     # Pavimento: il modulo originale non compilato contro il gold.
                     "bleu_vuoto": s["originale_baseline"]["bleu"],
                     "chrf_vuoto": s["originale_baseline"]["chrf"],
                     "guadagno_bleu": s["guadagno"]["bleu"], "chrf": s["generato"]["chrf"],
                     "chrf_baseline": s["originale_baseline"]["chrf"],
                     "guadagno_chrf": s["guadagno"]["chrf"],
                     "fuori_gold": r["bleu"]["paragrafi_fuori_gold"],
                     "bleu_estesa": r["bleu"]["estesa"]["generato"]["bleu"]}
        if "campi" in r:
            c = r["campi"]
            q = c["con_equivalenze"]
            riga |= {"gold_equivalenze": (c.get("equivalenze") or {}).get("versione", ""),
                     "corretti": c["esiti"]["corretto"], "errati": c["esiti"]["errato"],
                     "mancanti": c["esiti"]["mancante"]}
            riga |= {"tp": q["tp"], "fp": q["fp"], "fn": q["fn"], "precision": q["precision"],
                     "recall": q["recall"], "f1": q["f1"], "f1_rigoroso": c["rigoroso"]["f1"],
                     "indebiti": c["inserimenti_indebiti"]["scritti"],
                     "errati_solo_maiuscole": c["errati_solo_maiuscole"],
                     **{f"f1_{k}": v["f1"] for k, v in c["per"]["tipo"].items()}}
        if "protocollo" in r:
            p = r["protocollo"]
            riga |= {f"{k}_riusciti": v["riusciti"] for k, v in p["misure"].items()}
            riga |= {f"{k}_totale": v["totale"] for k, v in p["misure"].items()}
            riga["errori_critici_auto"] = p["errori_critici"]["totale_automatici"]
            v = p["vuoti"]
            riga |= {"vuoti_rispettati": v["rispettati"], "vuoti_totale": v["totale"]}
            for nome, conti in v["per_provenienza"].items():
                riga |= {f"vuoti_rispettati_{nome}": conti["rispettati"],
                         f"vuoti_totale_{nome}": conti["totale"],
                         f"indebiti_{nome}": conti["indebiti"]}
        if "bleu_campi" in r:
            riga |= {"bleu_campi": r["bleu_campi"]["bleu"], "chrf_campi": r["bleu_campi"]["chrf"]}
        if "dialogo" in r:
            d = r["dialogo"]
            riga |= {"turni": d["turni"], "richiesta_iniziale": d["richiesta_iniziale"],
                     "argomenti_coperti": len(d["argomenti_coperti"]),
                     "argomenti_mancanti": " ".join(d["argomenti_mancanti"]),
                     "export_richiesto": d["export_richiesto"],
                     "fuori_copione": len(d["fuori_copione"])}
        tabella.append(riga)
    return tabella


def _csv_tabella(percorso: Path, tabella: list[dict]) -> None:
    colonne = list(dict.fromkeys(k for riga in tabella for k in riga))
    _scrivi_csv(percorso, tabella, colonne)


def _esecuzioni(argomenti, caso) -> tuple[list[Esecuzione], list[str]]:
    if argomenti.generato:
        bozza = Path(argomenti.generato).resolve()
        report = Path(argomenti.report).resolve() if argomenti.report else \
            bozza.with_name("report.json")
        return [Esecuzione(nome=bozza.stem, bozza=bozza,
                           report=report if report.is_file() else None)], []
    return da_cartella_dati(argomenti.dati, caso.sha_originale, argomenti.sessione)


def esegui(argomenti, metriche: set[str]) -> int:
    try:
        caso = carica(argomenti.caso)
        if getattr(argomenti, "equivalenze", None):
            # Un'altra versione delle equivalenze dello stesso gold (es. V1 dopo l'errata V1.1).
            caso.equivalenze = carica_equivalenze(Path(argomenti.equivalenze), caso.sha_gold)
    except CasoNonValido as exc:
        print(f"Caso non valido: {exc}", file=sys.stderr)
        return 2
    if "campi" in metriche and caso.allineamento is None:
        print("Il caso non ha un allineamento gold/catalogo: eseguire "
              "laboratorio/allinea_gold.py.", file=sys.stderr)
        return 2
    esecuzioni, scartate = _esecuzioni(argomenti, caso)
    for voce in argomenti.nome or []:
        prefisso, _, nome = voce.partition("=")
        for e in esecuzioni:
            if (e.metadati.get("sessione") or "").startswith(prefisso) and nome:
                e.nome = nome
    if not esecuzioni:
        print("Nessuna bozza da valutare.", *scartate, sep="\n- ", file=sys.stderr)
        return 1

    gold = json.loads(caso.gold_json.read_text(encoding="utf-8"))
    originale, manuale = paragrafi(caso.originale), paragrafi(caso.manuale)
    etichetta = argomenti.etichetta or caso.id
    uscita = Path(argomenti.uscita) if argomenti.uscita else (
        CARTELLA / "esecuzioni" / f"{datetime.now():%Y%m%d-%H%M%S}-{etichetta}")
    righe = []
    for e in esecuzioni:
        cartella = uscita / e.nome
        cartella.mkdir(parents=True, exist_ok=True)
        metadati = dict(e.metadati)
        if consumo := metadati.get("consumi"):
            (cartella / "consumi.json").write_text(json.dumps(
                {"esecuzione": e.nome, **consumo}, ensure_ascii=False, indent=2),
                encoding="utf-8")
            metadati["consumi"] = {k: v for k, v in consumo.items()
                                   if k != "dettaglio_chiamate"}
        base = {"esecuzione": e.nome, "bozza": str(e.bozza), "sha256_bozza": sha256(e.bozza),
                "metadati": metadati}
        risultato = {}
        if "bleu" in metriche:
            risultato["bleu"] = bleu.valuta(confronta(originale, manuale, paragrafi(e.bozza),
                                                      caso.marcatori))
            (cartella / "bleu.json").write_text(json.dumps(
                base | risultato["bleu"], ensure_ascii=False, indent=2), encoding="utf-8")
            _scrivi_csv(cartella / "sezioni.csv", risultato["bleu"]["dettaglio"],
                        ["paragrafo", "tipo", "esatto", "bleu", "chrf",
                         "originale", "manuale", "generato"])
        if "campi" in metriche:
            try:
                if e.report is None:
                    raise ValueError("report.json non trovato accanto alla bozza")
                report = json.loads(e.report.read_text(encoding="utf-8"))
                risultato["campi"] = campi.valuta(gold, caso.allineamento, report,
                                                       caso.equivalenze)
            except ValueError as exc:
                risultato["campi_errore"] = str(exc)
            else:
                eq = caso.equivalenze or {}
                risultato["campi"]["equivalenze"] = {
                    k: eq.get(k) for k in ("versione", "file", "sha256")} if eq else None
                (cartella / "campi.json").write_text(json.dumps(
                    base | {"allineamento": caso.allineamento["codice_catalogo"]}
                    | risultato["campi"], ensure_ascii=False, indent=2), encoding="utf-8")
                _scrivi_csv(cartella / "campi.csv", risultato["campi"]["campi"],
                            ["gold_id", "catalogo", "tipo", "provenienza", "etichetta", "atteso",
                             "sistema", "esito", "esito_rigoroso", "regola",
                             "solo_maiuscole"])
                righe_campi = risultato["campi"]["campi"]
                risultato["protocollo"] = {"misure": protocollo.misure(righe_campi),
                                           "vuoti": protocollo.vuoti(righe_campi),
                                           "errori_critici": protocollo.errori_critici(
                                               righe_campi)}
                risultato["bleu_campi"] = bleu.campi(righe_campi)
                (cartella / "bleu_campi.json").write_text(json.dumps(
                    base | risultato["bleu_campi"], ensure_ascii=False, indent=2),
                    encoding="utf-8")
                (cartella / "protocollo.json").write_text(json.dumps(
                    base | risultato["protocollo"], ensure_ascii=False, indent=2),
                    encoding="utf-8")
                da_rivedere = risultato["protocollo"]["errori_critici"]["da_rivedere"]
                _scrivi_csv(cartella / "revisione.csv", da_rivedere,
                            list(da_rivedere[0]) if da_rivedere else ["gold_id"])
        if e.turni and caso.copione and caso.richiesta_iniziale:
            copione = json.loads(caso.copione.read_text(encoding="utf-8"))
            risultato["dialogo"] = dialogo.analizza(
                e.turni, copione, caso.richiesta_iniziale.read_text(encoding="utf-8"))
            (cartella / "dialogo.json").write_text(json.dumps(
                base | risultato["dialogo"], ensure_ascii=False, indent=2), encoding="utf-8")
            (cartella / "dialogo.md").write_text(
                dialogo.trascrizione(e.turni, risultato["dialogo"]), encoding="utf-8")
        righe.append((e, risultato))

    testo = _intestazione(caso, metriche)
    if "bleu" in metriche:
        testo += _sezione_bleu(righe)
    if "campi" in metriche:
        testo += _sezione_campi(righe) + _sezione_protocollo(righe)
    testo += _sezione_dialogo(righe)
    tabella = _tabella(righe)
    statistiche = statistiche_serie(tabella) if len(righe) > 1 else []
    if statistiche:
        testo += _sezione_serie(statistiche, len(righe))
    testo += ["Token: tutte le chiamate della sessione (analisi, decisioni iniziali, dialogo, "
              "chat). Secondi AI: analisi, dialogo e instradamento dei messaggi; il resto del "
              "tempo totale è dell'operatore (valutatore/consumi.py)."]
    incompleti = [f"{e.nome}: {'; '.join(e.metadati['consumi']['note'])}" for e, _ in righe
                  if (e.metadati.get("consumi") or {}).get("note")]
    if incompleti:
        testo += ["", "Conteggi dei token incompleti:"] + [f"- {voce}" for voce in incompleti]
    if scartate:
        testo += ["", "## Sessioni non valutate", ""] + [f"- {voce}" for voce in scartate]
    riepilogo = "\n".join(testo) + "\n"
    (uscita / "riepilogo.md").write_text(riepilogo, encoding="utf-8")
    _csv_tabella(uscita / "riepilogo.csv", tabella)
    if statistiche:
        _scrivi_csv(uscita / "serie.csv", statistiche, ["misura", "n", "media", "dev_std",
                                                        "min", "max"])
    print(riepilogo)
    print(f"Report: {uscita}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="valutatore", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    comandi = parser.add_subparsers(dest="comando", required=True)
    for nome, aiuto in (("valuta", "BLEU/chrF e precision/recall/F1"),
                        ("bleu", "BLEU e chrF sulle sezioni compilate"),
                        ("campi", "precision, recall e F1 per campo")):
        p = comandi.add_parser(nome, help=aiuto)
        p.add_argument("--caso", required=True, help="file JSON del caso (cartella casi/)")
        fonte = p.add_mutually_exclusive_group(required=True)
        fonte.add_argument("--generato", help="DOCX generato da valutare")
        fonte.add_argument("--dati", help="cartella backend/data di un'istanza dell'app")
        p.add_argument("--report", help="con --generato: il report.json della bozza")
        p.add_argument("--sessione", action="append",
                       help="con --dati: solo la sessione con questo ID o prefisso (ripetibile)")
        p.add_argument("--nome", action="append", metavar="SESSIONE=NOME",
                       help="con --dati: nome da mostrare per una sessione (ripetibile)")
        p.add_argument("--etichetta", help="nome della cartella dei risultati")
        p.add_argument("--uscita", help="cartella dei risultati (predefinita: esecuzioni/...)")
        p.add_argument("--equivalenze", help="file di equivalenze da usare al posto di quello "
                                             "del caso (stesso gold, es. la versione V1)")
    argomenti = parser.parse_args(argv)
    if argomenti.sessione and not argomenti.dati:
        parser.error("--sessione richiede --dati")
    metriche = {"valuta": {"bleu", "campi"}, "bleu": {"bleu"}, "campi": {"campi"}}
    return esegui(argomenti, metriche[argomenti.comando])


if __name__ == "__main__":
    raise SystemExit(main())
