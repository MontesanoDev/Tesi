"""Storico di tutte le esecuzioni, dalla R3.1 fino all'ultima architettura provata.

storico.csv ha una riga per sessione di compilazione, nell'ordine in cui le
esecuzioni sono state fatte. Le misure non si riscrivono mai: si aggiungono
righe. Ci finiscono anche i run falliti (nessun export), perché i token spesi e
il fallimento fanno parte del risultato. Ogni riga dice:

- quando, quale serie e run, una nota libera;
- le etichette della prova (colonne et_*), per esempio campi_per_chiamata=100:
  sono la variabile che si sta cambiando e servono a confrontare le varianti;
- quale architettura: commit e versione del laboratorio, profilo di compilazione,
  provider e modello, più i parametri che l'app ha usato davvero nell'analisi
  (segmenti, campi per segmento, temperatura, max_tokens, thinking), che servono
  a verificare le etichette;
- come è andata: BLEU sulle sezioni, precision/recall/F1, misure del protocollo,
  errori critici automatici, argomenti del copione coperti;
- quanto è costata: token di tutte le chiamate (analisi, dialogo, chat; input,
  cache e output dove l'app li registra) e tempi (totale, AI, operatore).

Comandi:

    # una prova fatta a mano nell'interfaccia del laboratorio
    uv run python laboratorio/storico.py aggiungi --caso casi/minervino-v1.json \\
        --sessione <ID o prefisso> --serie prova-a-mano --etichetta campi_per_chiamata=100

    # etichette aggiunte o corrette dopo (solo le colonne et_*, mai le misure)
    uv run python laboratorio/storico.py etichetta --serie r31-100campi campi_per_chiamata=100

    # varianti a confronto: medie per valore di un'etichetta o di una colonna
    uv run python laboratorio/storico.py confronta campi_per_chiamata

    uv run python laboratorio/storico.py mostra
"""

import argparse
import csv
import json
import re
import sqlite3
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fotografia import LAB, fotografa  # noqa: E402

from valutatore.__main__ import main as valutatore  # noqa: E402
from valutatore.caso import CasoNonValido, carica  # noqa: E402
from valutatore.consumi import consumi  # noqa: E402

CARTELLA = Path(__file__).resolve().parents[1]
STORICO = CARTELLA / "storico.csv"
ETICHETTA = "et_"  # prefisso delle colonne con le etichette, messe subito dopo «nota»
COLONNE = (
    "inizio", "serie", "run", "esito", "nota", "sessione", "caso",
    "commit", "versione_app", "profilo_compilazione", "provider", "modello",
    "segmenti", "campi_per_segmento_max", "campi_per_segmento", "temperatura", "max_tokens",
    "thinking", "reasoning_effort",
    "bleu", "guadagno_bleu", "chrf", "precision", "recall", "f1", "f1_rigoroso",
    "testi_source", "testi_source_tot", "testi_user", "testi_user_tot",
    "preferenze", "preferenze_tot", "checkbox", "checkbox_tot", "vuoti", "vuoti_tot",
    "indebiti", "errori_critici_auto", "argomenti_coperti", "turni_chat",
    "token_totali", "token_analisi", "token_dialogo", "token_chat",
    "token_input", "token_cache", "token_output", "token_ragionamento", "token_completi",
    "secondi_totali", "secondi_analisi", "secondi_ai", "secondi_operatore",
    "fotografia", "cartella",
)
# Colonne dello storico prese così come sono dal riepilogo del valutatore.
DAL_RIEPILOGO = ("bleu", "guadagno_bleu", "chrf", "precision", "recall", "f1", "f1_rigoroso",
                 "indebiti", "errori_critici_auto", "argomenti_coperti")
MISURE = {"testi_source": ("testi_source",), "testi_user": ("testi_user",),
          "preferenze": ("preferenze_sel",), "checkbox": ("checkbox_sel",),
          "vuoti": ("testi_vuoti", "preferenze_vuote", "checkbox_vuote")}
PARAMETRI = ("segmenti", "campi_per_segmento_max", "temperatura", "max_tokens", "thinking",
             "reasoning_effort")
MOSTRA = ("inizio", "serie", "run", "esito", "versione_app", "modello",
          "campi_per_segmento_max", "bleu", "f1", "testi_source", "token_totali",
          "secondi_totali")
CONFRONTO = ("f1", "precision", "recall", "bleu", "testi_source", "testi_user", "preferenze",
             "checkbox", "token_totali", "secondi_ai", "secondi_totali")


class EtichettaNonValida(ValueError):
    pass


def etichette(voci: list[str] | None) -> dict[str, str]:
    """«chiave=valore» → {chiave: valore}; chiave minuscola, con _ al posto degli spazi."""
    risultato = {}
    for voce in voci or []:
        chiave, uguale, valore = voce.partition("=")
        chiave = re.sub(r"[^a-z0-9_]+", "_", chiave.strip().casefold()).strip("_")
        if not uguale or not chiave:
            raise EtichettaNonValida(f"etichetta «{voce}»: serve la forma chiave=valore")
        risultato[chiave] = valore.strip()
    return risultato


def _relativo(percorso: Path | None) -> str:
    if percorso is None:
        return ""
    try:
        return str(Path(percorso).resolve().relative_to(CARTELLA))
    except ValueError:
        return str(percorso)


def _somma(valutazione: dict, chiavi: tuple[str, ...], suffisso: str):
    valori = [valutazione.get(f"{c}_{suffisso}") for c in chiavi]
    valori = [int(v) for v in valori if v not in (None, "")]
    return sum(valori) if valori else ""


def riga(*, serie: str, run, nota: str, consumo: dict, valutazione: dict | None,
         fotografia: dict, caso: str, ambiente: Path | None, cartella: Path | None,
         etichette: dict[str, str] | None = None) -> dict:
    """Una riga dello storico da consumi, riepilogo del valutatore e fotografia."""
    valutazione = valutazione or {}
    laboratorio, attivo = fotografia.get("laboratorio", {}), \
        (fotografia.get("modello") or {}).get("attivo") or {}
    token, secondi = consumo["token"], consumo["secondi"]
    parametri = consumo.get("parametri") or {}
    voce = {
        "inizio": consumo["inizio"], "serie": serie, "run": run if run is not None else "",
        "esito": "esportata" if consumo["export"] else "senza export", "nota": nota or "",
        **{ETICHETTA + k: v for k, v in (etichette or {}).items()},
        "sessione": consumo["sessione"], "caso": caso,
        "commit": (laboratorio.get("commit") or "")[:12],
        "versione_app": laboratorio.get("descrizione") or "",
        "profilo_compilazione": consumo["modello"]["profilo"] or "",
        "provider": consumo["modello"]["provider"] or attivo.get("provider") or "",
        "modello": consumo["modello"]["nome"] or attivo.get("modello") or "",
        **{k: parametri.get(k) for k in PARAMETRI},
        "campi_per_segmento": " ".join(str(n) for n in parametri.get("campi_per_segmento", [])),
        **{k: valutazione.get(k, "") for k in DAL_RIEPILOGO},
        "turni_chat": consumo["chiamate"]["turni_chat"],
        "token_totali": token["totale"], "token_analisi": token["analisi"],
        "token_dialogo": token["dialogo"], "token_chat": token["chat"],
        **{f"token_{k}": v for k, v in token["dettaglio_analisi_dialogo"].items()},
        "token_completi": "sì" if token["completi"] else "no",
        "secondi_totali": secondi["totale"], "secondi_analisi": secondi["analisi"],
        "secondi_ai": secondi["ai"], "secondi_operatore": secondi["operatore"],
        "fotografia": _relativo(ambiente), "cartella": _relativo(cartella),
    }
    for nome, chiavi in MISURE.items():
        voce[nome] = _somma(valutazione, chiavi, "riusciti")
        voce[f"{nome}_tot"] = _somma(valutazione, chiavi, "totale")
    return {k: ("" if v is None else v) for k, v in voce.items()}


def _ordina(colonne: list[str]) -> list[str]:
    """Colonne fisse nel loro ordine, etichette dopo «nota», sconosciute in fondo."""
    marcate = sorted(c for c in colonne if c.startswith(ETICHETTA))
    fisse = list(COLONNE)
    posizione = fisse.index("nota") + 1
    altre = [c for c in colonne if c not in COLONNE and not c.startswith(ETICHETTA)]
    return fisse[:posizione] + marcate + fisse[posizione:] + altre


def leggi(percorso: Path | None = None) -> tuple[list[str], list[dict]]:
    percorso = percorso or STORICO
    if not percorso.is_file():
        return list(COLONNE), []
    with percorso.open(newline="", encoding="utf-8") as ingresso:
        lettore = csv.DictReader(ingresso)
        return list(lettore.fieldnames or COLONNE), list(lettore)


def _riscrivi(percorso: Path, colonne: list[str], righe: list[dict]) -> None:
    temporaneo = percorso.with_suffix(".csv.tmp")
    with temporaneo.open("w", newline="", encoding="utf-8") as uscita:
        scrittore = csv.DictWriter(uscita, fieldnames=colonne, extrasaction="ignore")
        scrittore.writeheader()
        scrittore.writerows(righe)
    temporaneo.replace(percorso)


def aggiungi(righe: list[dict], percorso: Path | None = None) -> list[str]:
    """Aggiunge le righe nuove; restituisce le sessioni già presenti, che non si ripetono."""
    percorso = percorso or STORICO
    colonne, esistenti = leggi(percorso)
    presenti = {r["sessione"] for r in esistenti}
    nuove = [r for r in righe if r["sessione"] not in presenti]
    if not nuove:
        return [r["sessione"] for r in righe]
    tutte = list(dict.fromkeys([*colonne, *COLONNE, *(k for r in nuove for k in r)]))
    if tutte != colonne or not percorso.is_file():
        # Colonne nuove (un'etichetta o una versione futura): cambia l'intestazione, le
        # righe esistenti restano com'erano, con le celle nuove vuote.
        _riscrivi(percorso, _ordina(tutte), esistenti + nuove)
    else:
        with percorso.open("a", newline="", encoding="utf-8") as uscita:
            csv.DictWriter(uscita, fieldnames=colonne, extrasaction="ignore").writerows(nuove)
    return [r["sessione"] for r in righe if r["sessione"] in presenti]


def etichetta(scelta: dict[str, str], nuove: dict[str, str],
              percorso: Path | None = None) -> int:
    """Imposta etichette sulle righe che corrispondono alla scelta; «chiave=» le toglie.

    Tocca solo le colonne et_*: misure, token e tempi restano come sono stati registrati.
    """
    percorso = percorso or STORICO
    colonne, righe = leggi(percorso)
    scelte = [r for r in righe if all(
        r.get(k, "").startswith(v) if k == "sessione" else r.get(k, "") == v
        for k, v in scelta.items())]
    for r in scelte:
        for chiave, valore in nuove.items():
            r[ETICHETTA + chiave] = valore
    if scelte:
        tutte = list(dict.fromkeys([*colonne, *(ETICHETTA + k for k in nuove)]))
        vuote = [c for c in tutte if c.startswith(ETICHETTA) and not any(r.get(c) for r in righe)]
        _riscrivi(percorso, _ordina([c for c in tutte if c not in vuote]), righe)
    return len(scelte)


def _numero(testo) -> float | None:
    try:
        return float(testo)
    except (TypeError, ValueError):
        return None


def _cifre(misura: str) -> int:
    if misura.startswith(("token", "secondi")):
        return 0
    return 1 if misura in MISURE or misura in {"bleu", "chrf"} else 3


def _arrotonda(valore: float, cifre: int):
    return round(valore) if cifre == 0 else round(valore, cifre)


def confronta(colonna: str, righe: list[dict], misure: tuple[str, ...] = CONFRONTO) -> list[dict]:
    """Un gruppo per valore della colonna, nell'ordine in cui compare: medie sui run esportati."""
    gruppi: dict[str, list[dict]] = {}
    for r in righe:
        gruppi.setdefault(r.get(colonna, "") or "(senza)", []).append(r)
    risultato = []
    for valore, gruppo in gruppi.items():
        esportate = [r for r in gruppo if r.get("esito") == "esportata"]
        voce = {colonna: valore, "run": len(gruppo), "falliti": len(gruppo) - len(esportate),
                "serie": " ".join(dict.fromkeys(r.get("serie", "") for r in gruppo))}
        for misura in misure:
            valori = [v for r in esportate if (v := _numero(r.get(misura))) is not None]
            cifre = _cifre(misura)
            voce[misura] = _arrotonda(statistics.fmean(valori), cifre) if valori else None
            if len(valori) > 1:
                voce[f"{misura}_dev"] = _arrotonda(statistics.stdev(valori), cifre)
        risultato.append(voce)
    return risultato


def valutazioni(cartella: Path) -> dict[str, dict]:
    """Righe del riepilogo del valutatore, per sessione."""
    riepilogo = cartella / "riepilogo.csv"
    if not riepilogo.is_file():
        return {}
    with riepilogo.open(newline="", encoding="utf-8") as ingresso:
        return {r["sessione"]: r for r in csv.DictReader(ingresso) if r.get("sessione")}


def registra_run(*, dati: Path, sessioni: list[str], serie: str, run, nota: str,
                 fotografia: dict, caso: str, ambiente: Path | None, cartella: Path,
                 etichette: dict[str, str] | None = None, percorso: Path | None = None,
                 stampa=print) -> list[dict]:
    """Aggiunge allo storico le sessioni di un run, valutato in <cartella>/valutazione."""
    valutate = valutazioni(cartella / "valutazione")
    righe = [riga(serie=serie, run=run, nota=nota, consumo=(c := consumi(dati, s)),
                  valutazione=valutate.get(c["sessione"]), fotografia=fotografia, caso=caso,
                  ambiente=ambiente, cartella=cartella, etichette=etichette)
             for s in sessioni]
    ripetute = aggiungi(righe, percorso)
    for r in righe:
        if r["sessione"] in ripetute:
            stampa(f"Sessione {r['sessione'][:8]} già nello storico: non ripetuta.")
        else:
            stampa(f"Storico: {r['sessione'][:8]} {r['esito']}, {r['token_totali']} token, "
                   f"{r['secondi_totali']} s.")
    return righe


def _progetto(dati: Path, sessione: str) -> tuple[str, str]:
    with sqlite3.connect(f"file:{dati / 'mapi.db'}?mode=ro", uri=True) as db:
        trovata = db.execute("SELECT id, project_id FROM compilation_sessions WHERE id LIKE ?",
                             (f"{sessione}%",)).fetchall()
    if len(trovata) != 1:
        raise ValueError(f"{len(trovata)} sessioni corrispondono a «{sessione}»")
    return trovata[0]


def _aggiungi_a_mano(argomenti) -> int:
    try:
        caso = carica(argomenti.caso)
        marcate = etichette(argomenti.etichetta)
    except (CasoNonValido, EtichettaNonValida) as exc:
        print(exc, file=sys.stderr)
        return 2
    lab = Path(argomenti.lab)
    dati = lab / "backend" / "data"
    try:
        sessione, progetto = _progetto(dati, argomenti.sessione)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    if sessione in {r["sessione"] for r in leggi()[1]}:
        print(f"Sessione {sessione[:8]} già nello storico.", file=sys.stderr)
        return 1
    consumo = consumi(dati, sessione)
    cartella = CARTELLA / "esecuzioni" / "a-mano" / \
        f"{(consumo['inizio'] or '')[:10].replace('-', '')}-{sessione[:8]}"
    cartella.mkdir(parents=True, exist_ok=True)
    fotografia = fotografa(caso, lab, dati, progetto) | {
        "nota": "scattata quando la sessione è stata aggiunta allo storico, non prima del run"}
    ambiente = cartella / "ambiente.json"
    ambiente.write_text(json.dumps(fotografia, ensure_ascii=False, indent=2), encoding="utf-8")
    if consumo["export"]:
        valutatore(["valuta", "--caso", argomenti.caso, "--dati", str(dati),
                    "--sessione", sessione, "--uscita", str(cartella / "valutazione")])
    registra_run(dati=dati, sessioni=[sessione], serie=argomenti.serie, run=argomenti.run,
                 nota=argomenti.nota, fotografia=fotografia, caso=caso.id, ambiente=ambiente,
                 cartella=cartella, etichette=marcate)
    return 0


def _tabella(righe: list[dict], colonne: list[str]) -> None:
    def valore(r: dict, c: str) -> str:
        testo = r.get(c)
        testo = "–" if testo in (None, "") else str(testo)
        return testo[:16].replace("T", " ") if c == "inizio" else testo[:24]
    larghezze = {c: max(len(c), *(len(valore(r, c)) for r in righe)) for c in colonne}
    print("  ".join(c.ljust(larghezze[c]) for c in colonne))
    for r in righe:
        print("  ".join(valore(r, c).ljust(larghezze[c]) for c in colonne))


def _filtra(righe: list[dict], filtri: list[str] | None) -> list[dict]:
    for filtro in filtri or []:
        chiave, _, valore = filtro.partition("=")
        righe = [r for r in righe if r.get(chiave, r.get(ETICHETTA + chiave, "")) == valore]
    return righe


def _mostra(argomenti) -> int:
    colonne, righe = leggi()
    righe = _filtra(righe, argomenti.filtro)
    righe = righe[-argomenti.ultime:] if argomenti.ultime else righe
    if not righe:
        print(f"Nessuna riga nello storico ({STORICO}).")
        return 0
    marcate = [c for c in colonne if c.startswith(ETICHETTA)]
    _tabella(righe, [*MOSTRA[:3], *marcate, *MOSTRA[3:]])
    return 0


def _confronta(argomenti) -> int:
    colonne, righe = leggi()
    colonna = argomenti.colonna if argomenti.colonna in colonne else ETICHETTA + argomenti.colonna
    if colonna not in colonne:
        print(f"Né «{argomenti.colonna}» né «{colonna}» sono colonne dello storico.",
              file=sys.stderr)
        return 1
    righe = _filtra(righe, argomenti.filtro)
    if not righe:
        print("Nessuna riga da confrontare.")
        return 0
    gruppi = confronta(colonna, righe)
    for g in gruppi:  # media ± deviazione standard, quando i run sono almeno due
        for misura in CONFRONTO:
            if (dev := g.pop(f"{misura}_dev", None)) is not None:
                g[misura] = f"{g[misura]} ±{dev}"
    _tabella(gruppi, [colonna, "run", "falliti", *CONFRONTO, "serie"])
    print("\nMedia ± deviazione standard sui soli run esportati.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    comandi = parser.add_subparsers(dest="comando", required=True)
    p = comandi.add_parser("aggiungi", help="aggiunge una sessione fatta a mano nel laboratorio")
    p.add_argument("--caso", required=True)
    p.add_argument("--sessione", required=True, help="ID o prefisso della sessione")
    p.add_argument("--serie", required=True, help="es. prova-a-mano, esplorativa-r31")
    p.add_argument("--run", type=int)
    p.add_argument("--nota", default="", help="cosa è cambiato o cosa si voleva provare")
    p.add_argument("--etichetta", action="append", metavar="CHIAVE=VALORE",
                   help="variabile della prova, es. campi_per_chiamata=100 (ripetibile)")
    p.add_argument("--lab", default=str(LAB))
    e = comandi.add_parser("etichetta", help="aggiunge o corregge etichette su righe esistenti")
    e.add_argument("voci", nargs="+", metavar="CHIAVE=VALORE", help="«chiave=» toglie")
    e.add_argument("--serie")
    e.add_argument("--run")
    e.add_argument("--sessione", help="ID o prefisso")
    c = comandi.add_parser("confronta", help="medie per valore di un'etichetta o colonna")
    c.add_argument("colonna", help="etichetta (senza et_) o colonna, es. campi_per_chiamata")
    c.add_argument("--filtro", action="append", metavar="COLONNA=VALORE")
    m = comandi.add_parser("mostra", help="stampa lo storico in breve")
    m.add_argument("--ultime", type=int, help="solo le ultime N righe")
    m.add_argument("--filtro", action="append", metavar="COLONNA=VALORE")
    argomenti = parser.parse_args(argv)
    if argomenti.comando == "aggiungi":
        return _aggiungi_a_mano(argomenti)
    if argomenti.comando == "etichetta":
        scelta = {k: v for k in ("serie", "run", "sessione")
                  if (v := getattr(argomenti, k))}
        if not scelta:
            parser.error("etichetta: indicare --serie, --run o --sessione")
        try:
            n = etichetta(scelta, etichette(argomenti.voci))
        except EtichettaNonValida as exc:
            parser.error(str(exc))
        print(f"Etichette aggiornate su {n} righe.")
        return 0 if n else 1
    return _confronta(argomenti) if argomenti.comando == "confronta" else _mostra(argomenti)


if __name__ == "__main__":
    raise SystemExit(main())
