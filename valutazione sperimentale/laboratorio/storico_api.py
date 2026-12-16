"""Riga dello storico per un'esecuzione di esegui_api.py (dati isolati, codice dell'app ordinaria).

Come storico.py aggiungi, ma la fotografia è quella del repository dell'app ordinaria e
del modello usato davvero, e la riga ha tre colonne in più:

- costo_usd: stima dai token, con le tariffe DeepSeek di punta registrate in
  esecuzione.json (la chat registra solo il totale: contato tutto come input senza cache);
- errati: valori scritti diversi dal gold (con le equivalenze dichiarate);
- codice_app: impronta del codice backend/app usato, modifiche locali comprese.
"""

import argparse
import json
import sys
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CARTELLA))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fotografia import fotografa  # noqa: E402
from storico import aggiungi, etichette, riga, valutazioni  # noqa: E402

from valutatore.caso import carica  # noqa: E402
from valutatore.consumi import consumi  # noqa: E402


def stima_costo(consumo: dict, tariffe: dict) -> float:
    d = consumo["token"]["dettaglio_analisi_dialogo"]
    hit, ingresso, uscita = d.get("cache") or 0, d.get("input") or 0, d.get("output") or 0
    chat = consumo["token"]["chat"] or 0
    return round(((ingresso - hit + chat) * tariffe["input_miss"] + hit * tariffe["input_hit"]
                  + uscita * tariffe["output"]) / 1e6, 5)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    for nome in ("--caso", "--dati", "--sessione", "--serie", "--cartella"):
        p.add_argument(nome, required=True)
    p.add_argument("--run", type=int)
    p.add_argument("--nota", default="")
    p.add_argument("--etichetta", action="append")
    p.add_argument("--storico", help="file dello storico (predefinito: storico.csv)")
    a = p.parse_args()
    caso, cartella, dati = carica(a.caso), Path(a.cartella), Path(a.dati)
    esecuzione = json.loads((cartella / "esecuzione.json").read_text(encoding="utf-8"))
    foto = fotografa(caso, CARTELLA.parent, dati, esecuzione.get("progetto")) | {
        "modello_usato": esecuzione["modello_usato"], "codice_app": esecuzione["codice_app"]}
    ambiente = cartella / "ambiente.json"
    ambiente.write_text(json.dumps(foto, ensure_ascii=False, indent=2), encoding="utf-8")
    consumo = consumi(dati, a.sessione)
    valutazione = valutazioni(cartella / "valutazione").get(consumo["sessione"])
    voce = riga(serie=a.serie, run=a.run, nota=a.nota, consumo=consumo, valutazione=valutazione,
                fotografia=foto, caso=caso.id, ambiente=ambiente, cartella=cartella,
                etichette=etichette(a.etichetta))
    campi = {}
    campi_json = next((cartella / "valutazione").glob("*/campi.json"), None)
    if campi_json:
        campi = json.loads(campi_json.read_text(encoding="utf-8"))
    voce |= {"costo_usd": stima_costo(consumo, esecuzione["tariffe_usd_per_milione"]),
             "errati": (campi.get("esiti") or {}).get("errato", ""),
             "codice_app": esecuzione["codice_app"]["sha256_backend_app"][:12]}
    voce["provider"] = voce["provider"] or esecuzione["modello_usato"]["provider"]
    voce["modello"] = voce["modello"] or esecuzione["modello_usato"]["modello"]
    if aggiungi([voce], Path(a.storico) if a.storico else None):
        print(f"Sessione {consumo['sessione'][:8]} già nello storico.")
        return 1
    print(f"Storico: {caso.id} run {a.run} {voce['esito']}; F1 {voce['f1'] or '–'}, "
          f"P {voce['precision'] or '–'}, R {voce['recall'] or '–'}, errati {voce['errati']}, "
          f"indebiti {voce['indebiti']}, BLEU {voce['bleu'] or '–'}, {voce['token_totali']} token, "
          f"{voce['costo_usd']} USD, {voce['secondi_totali']} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
