#!/usr/bin/env python3
"""Mostra le prove e l'evoluzione delle metriche usando soltanto storico.csv.

    python3 "valutazione sperimentale/vedi_storico.py"
    python3 "valutazione sperimentale/vedi_storico.py" --filtro caso=minervino-v1
    python3 "valutazione sperimentale/vedi_storico.py" --ultime 5 --dettagli
    python3 "valutazione sperimentale/vedi_storico.py" --html
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

from storico_html import documento

STORICO = Path(__file__).with_name("storico.csv")
VISTA_HTML = (
    STORICO.resolve().parents[1] / "backend/data/compilation-audit/storico-valutazioni.html"
)
ASSENTE = "—"
METRICHE = {"bleu": "BLEU", "precision": "Precision", "recall": "Recall", "f1": "F1"}


def numero(valore, decimali=0, segno=False):
    if valore is None or valore == "":
        return ASSENTE
    formato = f"{'+' if segno else ''},.{decimali}f"
    return format(float(valore), formato).translate(str.maketrans(",.", ".,"))


def data_ordinabile(riga):
    try:
        data = datetime.fromisoformat(riga["inizio"])
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)
    return data if data.tzinfo else data.replace(tzinfo=UTC)


def tabella(intestazione, righe):
    larghezze = [max(map(len, colonna)) for colonna in zip(intestazione, *righe, strict=True)]
    for riga in [intestazione, ["─" * n for n in larghezze], *righe]:
        print("  ".join(cella.ljust(n) for cella, n in zip(riga, larghezze, strict=True)).rstrip())


def sviluppo(righe):
    """Delta rispetto alla precedente misura dello stesso caso e tipo di prova."""
    precedenti = {}
    delta = {}
    for riga in righe:
        caso = riga.get("caso")
        if not caso or riga.get("esito") != "esportata" or not riga.get("f1"):
            continue
        chiave = (caso, riga.get("et_tipo_prova"))
        precedente = precedenti.get(chiave)
        if precedente:
            misure = {
                k: float(riga[k]) - float(precedente[k])
                for k in METRICHE if riga.get(k) and precedente.get(k)
            }
            delta[riga["sessione"]] = (precedente["sessione"], misure)
        precedenti[chiave] = riga
    return delta


def riepilogo(righe):
    serie = defaultdict(Counter)
    for riga in righe:
        serie[riga["caso"], riga["serie"]][riga["esito"]] += 1
    conteggi = []
    for (caso, nome), esiti_serie in serie.items():
        totale = sum(esiti_serie.values())
        esportate = esiti_serie.get("esportata", 0)
        conteggi.append((caso, nome, str(totale), str(esportate), str(totale - esportate)))
    tabella(("Caso", "Serie", "Run", "Export", "Senza export"), conteggi)


def mostra_run(riga, confronto, dettagli):
    etichette = ", ".join(f"{k[3:]}={v}" for k, v in riga.items() if k.startswith("et_") and v)
    data = riga["inizio"].replace("T", " ")
    print(f"\n{data}  ·  {riga['serie']}  ·  run {riga.get('run') or ASSENTE}"
          f"  ·  {riga['sessione'][:8]}  ·  {riga['esito']}")
    provider = " / ".join(riga[k] for k in ("provider", "modello") if riga.get(k))
    print(f"  {riga['caso']}  ·  {provider or ASSENTE}  ·  "
          f"profilo {riga.get('profilo_compilazione') or ASSENTE}"
          f"  ·  commit {riga.get('commit') or ASSENTE}")
    if etichette:
        print(f"  {etichette}")
    valori = "  ·  ".join(
        f"{nome} {numero(riga.get(k), 1 if k == 'bleu' else 3)}" for k, nome in METRICHE.items()
    )
    print(f"  {valori}")
    if riga.get("testi_source_tot"):
        print(f"  Testi SOURCE {riga.get('testi_source') or ASSENTE}/{riga['testi_source_tot']}"
              f"  ·  testi USER {riga.get('testi_user') or ASSENTE}/"
              f"{riga.get('testi_user_tot') or ASSENTE}"
              f"  ·  indebiti {riga.get('indebiti') or ASSENTE}")
    parziale = " (conteggio incompleto)" if riga.get("token_completi") == "no" else ""
    ai, durata = riga.get("secondi_ai"), riga.get("secondi_totali")
    anomalia = (
        " (supera la durata registrata)" if ai and durata and float(ai) > float(durata) else ""
    )
    print(f"  Token {numero(riga.get('token_totali'))}{parziale}"
          f"  ·  tempo AI {numero(ai, 1)} s{anomalia}"
          f"  ·  durata {numero(durata, 1)} s")
    if confronto:
        sessione, misure = confronto
        variazioni = "  ·  ".join(
            f"{METRICHE[k]} {numero(v, 1 if k == 'bleu' else 3, segno=True)}"
            for k, v in misure.items()
        )
        print(f"  Δ rispetto a {sessione[:8]}  ·  {variazioni}")
    if riga.get("nota"):
        print(f"  {riga['nota']}")
    if dettagli:
        for campo, valore in riga.items():
            if valore:
                print(f"    {campo} = {valore}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", type=Path, default=STORICO,
                        help="percorso di uno storico alternativo")
    parser.add_argument("--filtro", action="append", default=[], metavar="COLONNA=VALORE",
                        help="filtro esatto ripetibile, anche sulle etichette senza prefisso et_")
    parser.add_argument("--ultime", type=int, metavar="N", help="mostra le ultime N prove")
    parser.add_argument("--dettagli", action="store_true",
                        help="mostra ogni valore presente nel CSV nel terminale")
    parser.add_argument("--html", type=Path, nargs="?", const=VISTA_HTML, metavar="FILE",
                        help="genera la vista grafica HTML, con percorso facoltativo")
    args = parser.parse_args(argv)
    if args.ultime is not None and args.ultime < 1:
        parser.error("--ultime richiede un numero positivo")
    try:
        with args.csv.open(encoding="utf-8-sig", newline="") as file:
            lettore = csv.DictReader(file)
            colonne = set(lettore.fieldnames or [])
            if not {"inizio", "caso", "serie", "esito", "sessione"} <= colonne:
                parser.error("il CSV deve contenere inizio, caso, serie, esito e sessione")
            righe = list(lettore)
            if any(None in riga or None in riga.values() for riga in righe):
                parser.error("una riga del CSV ha un numero di campi diverso dall’intestazione")
            righe.sort(key=data_ordinabile)
    except (OSError, UnicodeError, csv.Error) as errore:
        print(f"Impossibile leggere {args.csv}: {errore}", file=sys.stderr)
        return 1
    for filtro in args.filtro:
        colonna, separatore, valore = filtro.partition("=")
        colonna = colonna if colonna in colonne else "et_" + colonna
        if not separatore or colonna not in colonne:
            parser.error(f"filtro non valido: {filtro}")
        righe = [r for r in righe if r.get(colonna) == valore]
    visibili = righe[-args.ultime:] if args.ultime else righe
    if args.html:
        if args.html.resolve() == args.csv.resolve():
            parser.error("--html richiede un percorso diverso dal CSV")
        try:
            args.html.parent.mkdir(parents=True, exist_ok=True)
            args.html.write_text(documento(visibili, numero), encoding="utf-8")
        except OSError as errore:
            print(f"Impossibile scrivere {args.html}: {errore}", file=sys.stderr)
            return 1
        print(args.html.resolve())
        return 0
    if not righe:
        print(f"Nessuna prova corrispondente in {args.csv}.")
        return 0
    confronti = sviluppo(righe)
    riepilogo(visibili)
    for riga in visibili:
        mostra_run(riga, confronti.get(riga["sessione"]), args.dettagli)
    print("\nΔ confronta l’ultima prova misurata dello stesso caso e tipo nel filtro."
          " Le variazioni possono includere cambi di modello, configurazione o flusso.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
