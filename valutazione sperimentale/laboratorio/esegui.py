"""Un'esecuzione da protocollo, dalla preparazione al riepilogo della serie.

    uv run python laboratorio/esegui.py --caso casi/minervino-v1.json --serie baseline --run 1

1. controlla il caso (hash) e il laboratorio: raggiungibile, modello configurato,
   allineamento gold → catalogo valido sul commit corrente;
2. salva la fotografia della configurazione (ambiente.json). Dal secondo run in
   poi la confronta con il primo: la serie vuole materiali e configurazione identici;
3. crea un progetto nuovo con fonti e modulo, quindi una sessione nuova;
4. stampa le istruzioni per l'operatore e registra lo stato finché la bozza non
   viene esportata. Ctrl-C chiude un'esecuzione fallita, che resta nella serie;
5. valuta la bozza, aggiunge il run a storico.csv (anche se fallito, con token
   e tempi) e rifà il riepilogo di tutta la serie.

Tutto va in esecuzioni/serie-<nome>/: una cartella per run (ambiente.json,
registrazione/, valutazione/) e riepilogo/ della serie. Una cartella di run
esistente non viene mai sovrascritta: tutte le prove si conservano.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fotografia import LAB, fotografa  # noqa: E402
from prepara_caso import _richiesta, prepara  # noqa: E402
from registra import registra  # noqa: E402
from storico import EtichettaNonValida, etichette, registra_run  # noqa: E402

from valutatore.__main__ import main as valutatore  # noqa: E402
from valutatore.caso import CasoNonValido, carica  # noqa: E402

CARTELLA = Path(__file__).resolve().parents[1]
# Parti della fotografia che devono restare uguali fra i run di una serie. Il codice del
# valutatore è registrato ma non vincola: valuta dopo e la serie si rivaluta tutta insieme.
INVARIANTI = (("laboratorio", "commit"), ("laboratorio", "modifiche_non_committate"),
              ("dipendenze",), ("modello", "attivo"), ("caso",))


def _parte(fotografia: dict, chiavi: tuple[str, ...]):
    for chiave in chiavi:
        fotografia = (fotografia or {}).get(chiave)
    return fotografia


def differenze(prima: dict, adesso: dict) -> list[str]:
    """Le parti invarianti della configurazione che sono cambiate dal primo run."""
    return [".".join(c) for c in INVARIANTI if _parte(prima, c) != _parte(adesso, c)]


def _sessioni(run: list[dict]) -> list[str]:
    """Argomenti del valutatore: le sessioni dei run, mostrate col nome del run."""
    argomenti = []
    for r in run:
        for i, sessione in enumerate(r["sessioni"]):
            nome = f"run-{r['run']}" + (f"-{i + 1}" if len(r["sessioni"]) > 1 else "")
            argomenti += ["--sessione", sessione, "--nome", f"{sessione}={nome}"]
    return argomenti


def _istruzioni(caso, titolo: str, frontend: str) -> str:
    richiesta = caso.richiesta_iniziale.read_text(encoding="utf-8").strip()
    return f"""
Pronto. Apri {frontend} e il progetto «{titolo}».

1. Nella chat seleziona il modulo e invia, così com'è, la richiesta iniziale:

   {richiesta}

2. Alle domande rispondi solo con la voce pertinente del copione, copiata senza modifiche.
   Elenco delle voci e quando usarle:   uv run python laboratorio/copione.py
   Testo di una voce:                    uv run python laboratorio/copione.py <voce>
   Non suggerire argomenti che il sistema non chiede e non correggerlo.

3. Quando il sistema ha finito o si è fermato, chiedi l'export con la voce T2.
   Se l'export fallisce non ritentare: chiudi con Ctrl-C, il fallimento resta nella serie.

Il registratore salva ogni versione dello stato e si ferma da solo dopo l'export.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--caso", required=True)
    parser.add_argument("--serie", required=True, help="nome della serie, es. baseline-r31")
    parser.add_argument("--run", type=int, required=True, help="numero del run nella serie")
    parser.add_argument("--lab", default=str(LAB), help="worktree del laboratorio")
    parser.add_argument("--api", default="http://127.0.0.1:8100")
    parser.add_argument("--frontend", default="http://localhost:5273")
    parser.add_argument("--nota", default="",
                        help="per lo storico: cosa cambia in questa serie o in questo run")
    parser.add_argument("--etichetta", action="append", metavar="CHIAVE=VALORE",
                        help="variabile della serie per lo storico, es. campi_per_chiamata=100 "
                             "(ripetibile; dal secondo run si eredita)")
    parser.add_argument("--forza", action="store_true",
                        help="procede anche se la configurazione differisce dal primo run")
    argomenti = parser.parse_args()

    try:
        caso = carica(argomenti.caso)
        marcate = etichette(argomenti.etichetta)
    except (CasoNonValido, EtichettaNonValida) as exc:
        print(exc, file=sys.stderr)
        return 2
    lab = Path(argomenti.lab)
    dati = lab / "backend" / "data"
    serie = CARTELLA / "esecuzioni" / f"serie-{argomenti.serie}"
    cartella = serie / f"run-{argomenti.run}"
    if cartella.exists():
        print(f"{cartella} esiste già: le esecuzioni non si sovrascrivono.", file=sys.stderr)
        return 1

    _richiesta(argomenti.api.rstrip("/"), "GET", "/api/projects")  # istanza raggiungibile
    fotografia = fotografa(caso, lab, dati)
    problemi = []
    if not fotografia["modello"]["configurato"]:
        problemi.append("nessun modello AI configurato nel laboratorio")
    if not fotografia["allineamento"].get("valido"):
        problemi.append("il codice del catalogo è cambiato dopo l'allineamento: rieseguire "
                        "laboratorio/allinea_gold.py e controllare il risultato")
    if fotografia["laboratorio"]["modifiche_non_committate"]:
        problemi.append("il worktree del laboratorio ha modifiche non committate")
    registro = serie / "serie.json"
    stato_serie = json.loads(registro.read_text(encoding="utf-8")) if registro.is_file() else \
        {"serie": argomenti.serie, "caso": caso.id, "dati": str(dati), "run": []}
    primo = serie / f"run-{stato_serie['run'][0]['run']}" / "ambiente.json" \
        if stato_serie["run"] else None
    if primo and primo.is_file():
        cambiate = differenze(json.loads(primo.read_text(encoding="utf-8")), fotografia)
        if cambiate:
            problemi.append("configurazione diversa dal primo run della serie: "
                            + ", ".join(cambiate))
    # Le etichette descrivono la serie: tutti i run hanno le stesse, prese dal primo.
    if "etichette" in stato_serie:
        if marcate and marcate != stato_serie["etichette"]:
            problemi.append(f"etichette diverse da quelle della serie: {marcate} invece di "
                            f"{stato_serie['etichette']}")
        marcate = marcate or stato_serie["etichette"]
    stato_serie.setdefault("etichette", marcate)
    if problemi and not argomenti.forza:
        print("Esecuzione non avviata:", *problemi, sep="\n- ", file=sys.stderr)
        return 1

    cartella.mkdir(parents=True)
    iniziata = datetime.now().astimezone().isoformat(timespec="seconds")
    titolo = f"{caso.progetto.get('titolo', caso.id)} - {argomenti.serie} run {argomenti.run}"
    progetto = prepara(caso, titolo, argomenti.api)
    fotografia = fotografa(caso, lab, dati, progetto)
    (cartella / "ambiente.json").write_text(json.dumps(
        fotografia | {"forzata_nonostante": problemi}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(_istruzioni(caso, titolo, argomenti.frontend))
    punti = registra(dati, cartella / "registrazione", progetto)

    voce = {"run": argomenti.run, "progetto": progetto, "iniziata": iniziata,
            "finita": datetime.now().astimezone().isoformat(timespec="seconds"),
            "sessioni": list(punti), "export": any(p["export"] for p in punti.values()),
            "checkpoint": punti, "nota": argomenti.nota, "etichette": marcate,
            "forzata_nonostante": problemi}
    stato_serie["run"] = [r for r in stato_serie["run"] if r["run"] != argomenti.run] + [voce]
    serie.mkdir(parents=True, exist_ok=True)
    registro.write_text(json.dumps(stato_serie, ensure_ascii=False, indent=2), encoding="utf-8")

    if not voce["export"]:
        print("Nessuna bozza esportata: l'esecuzione resta nella serie come fallita.")
    else:
        valutatore(["valuta", "--caso", argomenti.caso, "--dati", str(dati),
                    *_sessioni([voce]), "--uscita", str(cartella / "valutazione")])
    if voce["sessioni"]:
        registra_run(dati=dati, sessioni=voce["sessioni"], serie=argomenti.serie,
                     run=argomenti.run, nota=argomenti.nota, fotografia=fotografia,
                     caso=caso.id, ambiente=cartella / "ambiente.json", cartella=cartella,
                     etichette=marcate)
    esportate = [r for r in stato_serie["run"] if r["export"]]
    if esportate:
        print("\nRiepilogo della serie:")
        valutatore(["valuta", "--caso", argomenti.caso, "--dati", str(dati),
                    *_sessioni(esportate), "--uscita", str(serie / "riepilogo")])
    fallite = [r["run"] for r in stato_serie["run"] if not r["export"]]
    if fallite:
        print(f"Run senza bozza esportata, da riportare come fallimenti: {fallite}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
