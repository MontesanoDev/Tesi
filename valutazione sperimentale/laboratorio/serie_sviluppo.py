"""Run di sviluppo: 5 run per caso, una alla volta, per i motori di un «giro».

Giro 2026-12-15 (predefinito per riprodurre le run già fatte): sei casi di sviluppo,
v4-misurato contro rilascio/v6, 60 run. Giro 2026-12-16: rilascio/v6.1 su Minervino V2,
Trapani, CRAA, Cesano, Bella e Catanzaro solo bando, più v4-misurato sul solo Catanzaro solo
bando (35 run), tetto 6 USD, copione con l'errata del 16 dicembre. Giro 2026-12-17:
rilascio/v6.2 sugli stessi sei casi (30 run), tetto 6 USD, stesso copione. Ogni run è
un'esecuzione di esegui_api.py con il motore del worktree del tag (LAB_BACKEND) e il controllo
dell'impronta: una run con codice diverso da quello del tag non parte.

Ordine: per ogni giro (run 1…5) i casi ruotano di una posizione e, caso per caso, il
motore che parte per primo si alterna. Così ora del giorno e stato dell'API pesano in
modo simile su versioni e casi.

Tetto di spesa: la serie si ferma prima di una run se il costo già speso (sistema e
operatore) supera TETTO_USD, o se, dopo un giro completo, la proiezione sulle run che
mancano lo supererebbe. Una run già presente (cartella esistente) si salta: lo script si
può rilanciare dopo un'interruzione.

Dalla cartella «valutazione sperimentale»:

    /home/montesano/tesi/backend/.venv/bin/python laboratorio/serie_sviluppo.py \
        [--giro 2026-12-16|2026-12-17|test-terzi-2026-12-18|sensibilita-polimi-2026-12-21] \
        [--prova]

Con --prova stampa solo l'ordine delle run. Prima di ogni run, oltre al tetto, la serie si
ferma se la spesa più la run più cara vista finora lo supererebbe.

Credito: se l'API risponde 402 (credito esaurito) o due run di fila non riescono ad avviare
la compilazione, la serie si ferma. Le run fallite per questo motivo non sono esiti del
motore: si spostano in esecuzioni/archivio prima di riprendere (è successo il 15 dicembre
dalla run 23 in poi).
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
PYTHON = Path("/home/montesano/tesi/backend/.venv/bin/python")
RUN_PER_CASO = 5
MAX_TURNI = 12
LIMITE_SECONDI = 45 * 60
VERSIONI = {
    "v4": {"serie": "sviluppo-v4", "backend": "/home/montesano/tesi-rilascio-v4/backend",
           "impronta": "96bc27a1b858", "tag": "v4-misurato"},
    "v6": {"serie": "sviluppo-v6", "backend": "/home/montesano/tesi-rilascio-v6/backend",
           "impronta": "5f5087a34b76", "tag": "rilascio/v6"},
    "v6.1": {"serie": "sviluppo-v6.1", "backend": "/home/montesano/tesi-rilascio-v6.1/backend",
             "impronta": "f8cb5dfb0e6b", "tag": "rilascio/v6.1"},
    "v6.2": {"serie": "sviluppo-v6.2", "backend": "/home/montesano/tesi-rilascio-v6.2/backend",
             "impronta": "87e72a7e4f76", "tag": "rilascio/v6.2"},
    "v6-finale": {"serie": "test-terzi-v6-finale",
                  "backend": "/home/montesano/tesi-v6-finale/backend",
                  "impronta": "f8cb5dfb0e6b", "tag": "v6-finale"},
}
GIRI = {
    "2026-12-15": {
        "storico": "storico-sviluppo.csv", "registro": "sviluppo-2026-12-15.log",
        "tetto": 15.0,
        "casi": {c: ["v4", "v6"] for c in ["minervino-v2", "catanzaro-v1", "trapani-v1",
                                          "craa-v1", "cesano-v1", "bella-v1"]},
        "nota": "sviluppo 15/12/2026: v4-misurato contro rilascio/v6, 5 run per caso in sequenza"},
    "2026-12-16": {
        "storico": "storico-sviluppo-2026-12-16.csv", "registro": "sviluppo-2026-12-16.log",
        "tetto": 6.0,
        "casi": {"minervino-v2": ["v6.1"], "catanzaro-v1-solo-bando": ["v4", "v6.1"],
                 "trapani-v1": ["v6.1"], "craa-v1": ["v6.1"], "cesano-v1": ["v6.1"],
                 "bella-v1": ["v6.1"]},
        "nota": "sviluppo 16/12/2026: rilascio/v6.1 (e v4-misurato su Catanzaro solo bando), "
                "5 run per caso in sequenza, copione con errata 2026-12-16"},
    "2026-12-17": {
        "storico": "storico-sviluppo-2026-12-17.csv", "registro": "sviluppo-2026-12-17.log",
        "tetto": 6.0,
        "casi": {c: ["v6.2"] for c in ["minervino-v2", "catanzaro-v1-solo-bando", "trapani-v1",
                                      "craa-v1", "cesano-v1", "bella-v1"]},
        "nota": "sviluppo 17/12/2026: rilascio/v6.2, 5 run per caso in sequenza, copione con "
                "errata 2026-12-16"},
    # Misura finale sul set di test (enti terzi): casi fuori dal repository (prepara_test_terzi.py),
    # copioni del set senza l'errata, serie proprie anche per v4.
    "test-terzi-2026-12-18": {
        "storico": "test-terzi/storico-test-terzi.csv", "registro": "test-terzi-2026-12-18.log",
        "tetto": 8.0, "cartella_casi": "/home/montesano/tesi-test/lab/casi",
        "serie": {"v4": "test-terzi-v4", "v6-finale": "test-terzi-v6-finale"},
        "casi": {c: ["v6-finale", "v4"] for c in ["marina-all1-v1", "marina-all2-v1",
                                                  "marina-all3-v1", "polimi-v1"]},
        "nota": "test 18/12/2026: set di enti terzi, v6-finale e v4-misurato, 5 run per caso in "
                "sequenza, copioni del set"},
    # Analisi di sensibilità post-hoc (21/12/2026), separata dalla misura finale: solo
    # Politecnico, copione del set più la voce «decisione già comunicata» dell'errata del 16/12
    # (~/tesi-test/lab/DEVIAZIONE-COPIONE.md). Serie e storico propri.
    "sensibilita-polimi-2026-12-21": {
        "storico": "test-terzi/sensibilita-polimi/storico-sensibilita-polimi.csv",
        "registro": "sensibilita-polimi-2026-12-21.log", "tetto": 1.0,
        "cartella_casi": "/home/montesano/tesi-test/lab/casi-sensibilita",
        "serie": {"v4": "sensibilita-polimi-v4", "v6-finale": "sensibilita-polimi-v6-finale"},
        "casi": {"polimi-v1": ["v6-finale", "v4"]},
        "etichette": ["copione=polimi-copione-v1.1", "analisi=sensibilita-post-hoc"],
        "nota": "sensibilità post-hoc 21/12/2026: Politecnico, v6-finale e v4-misurato, 5 run per "
                "versione in sequenza, copione del set più la voce «decisione già comunicata»"},
}
GIRO = GIRI["2026-12-15"]
STORICO = CARTELLA / GIRO["storico"]
REGISTRO = CARTELLA / "esecuzioni" / GIRO["registro"]
TETTO_USD = GIRO["tetto"]


def scegli(giro: str) -> None:
    global GIRO, STORICO, REGISTRO, TETTO_USD
    GIRO = GIRI[giro]
    STORICO = CARTELLA / GIRO["storico"]
    REGISTRO = CARTELLA / "esecuzioni" / GIRO["registro"]
    TETTO_USD = GIRO["tetto"]


def piano() -> list[tuple[int, str, str]]:
    ordine, alterna, casi = [], 0, list(GIRO["casi"])
    for run in range(1, RUN_PER_CASO + 1):
        inizio = (run - 1) % len(casi)
        for caso in casi[inizio:] + casi[:inizio]:
            versioni = GIRO["casi"][caso]
            if len(versioni) > 1:
                versioni = versioni if alterna % 2 == 0 else versioni[::-1]
                alterna += 1
            ordine.extend((run, caso, v) for v in versioni)
    return ordine


def serie(versione: str) -> str:
    return (GIRO.get("serie") or {}).get(versione) or VERSIONI[versione]["serie"]


def cartella_run(run: int, caso: str, versione: str) -> Path:
    return CARTELLA / "esecuzioni" / f"serie-{serie(versione)}" / f"{caso}-run{run}"


def costo_operatore(run: int, caso: str, versione: str) -> float:
    esecuzione = cartella_run(run, caso, versione) / "esecuzione.json"
    if not esecuzione.is_file():
        return 0.0
    dati = json.loads(esecuzione.read_text(encoding="utf-8"))
    return (dati.get("operatore") or {}).get("costo_usd") or 0.0


def costi_run() -> list[float]:
    """Costo stimato di ogni run del giro già fatta: sistema (storico) più operatore."""
    sistema = {}
    if STORICO.is_file():
        with STORICO.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                sistema[r["cartella"]] = float(r["costo_usd"] or 0)
    costi = []
    for run, caso, v in piano():
        cartella = cartella_run(run, caso, v)
        if cartella.exists():
            proprio = next((c for nome, c in sistema.items()
                            if Path(nome).name == cartella.name
                            and Path(nome).parent.name == cartella.parent.name), 0.0)
            costi.append(proprio + costo_operatore(run, caso, v))
    return costi


def speso() -> float:
    return sum(costi_run())


def registra(testo: str) -> None:
    riga = f"{datetime.now().astimezone().isoformat(timespec='seconds')} {testo}"
    print(riga, flush=True)
    with REGISTRO.open("a", encoding="utf-8") as f:
        f.write(riga + "\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--prova", action="store_true")
    p.add_argument("--giro", choices=list(GIRI), default="2026-12-15")
    a = p.parse_args()
    scegli(a.giro)
    ordine = piano()
    if a.prova:
        for i, (run, caso, v) in enumerate(ordine, 1):
            print(f"{i:2d}. run {run} {caso:24s} {v}")
        return 0
    fatte, senza_avvio = 0, 0
    STORICO.parent.mkdir(parents=True, exist_ok=True)
    registra(f"inizio: {len(ordine)} run, tetto {TETTO_USD} USD, già spesi {speso():.3f} USD")
    for i, (run, caso, v) in enumerate(ordine, 1):
        if cartella_run(run, caso, v).exists():
            continue
        costi = costi_run()
        gia = sum(costi)
        if gia >= TETTO_USD or (costi and gia + max(costi) > TETTO_USD):
            registra(f"STOP: spesi {gia:.3f} USD; con la run più cara vista "
                     f"({max(costi or [0]):.3f}) si supererebbe il tetto di {TETTO_USD}")
            return 2
        if fatte and fatte % 12 == 0:
            completate = sum(1 for r, c, w in ordine if cartella_run(r, c, w).exists())
            proiezione = gia / completate * len(ordine)
            if proiezione > TETTO_USD:
                registra(f"STOP: proiezione {proiezione:.2f} USD oltre il tetto ({gia:.3f} "
                         f"spesi su {completate} run)")
                return 2
        voce = VERSIONI[v]
        casi = GIRO.get("cartella_casi", "casi")
        comando = [str(PYTHON), "laboratorio/esegui_api.py", "--caso", f"{casi}/{caso}.json",
                   "--serie", serie(v), "--run", str(run), "--nota", GIRO["nota"],
                   "--etichetta", f"versione={v}", "--etichetta", f"tag={voce['tag']}",
                   "--impronta", voce["impronta"], "--storico", str(STORICO),
                   "--max-turni", str(MAX_TURNI),
                   *sum((["--etichetta", e] for e in GIRO.get("etichette", [])), [])]
        ambiente = {k: x for k, x in os.environ.items()
                    if not k.startswith(("MAPI_", "DEEPSEEK_"))} | {"LAB_BACKEND": voce["backend"]}
        registra(f"[{i}/{len(ordine)}] {v} {caso} run {run}: avvio (spesi {gia:.3f} USD)")
        inizio = time.monotonic()
        log = cartella_run(run, caso, v).parent / f"{caso}-run{run}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        try:
            with log.open("w", encoding="utf-8") as uscita:
                esito = subprocess.run(comando, cwd=CARTELLA, env=ambiente, stdout=uscita,
                                       stderr=subprocess.STDOUT, timeout=LIMITE_SECONDI).returncode
        except subprocess.TimeoutExpired:
            esito = "timeout"
        fatte += 1
        coda = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
        registra(f"[{i}/{len(ordine)}] {v} {caso} run {run}: esito {esito} in "
                 f"{time.monotonic() - inizio:.0f} s; {coda[0][:200] if coda else ''}")
        if not cartella_run(run, caso, v).exists():
            registra("STOP: la run non ha creato la sua cartella (errore prima della partenza)")
            return 3
        testo_log = log.read_text(encoding="utf-8", errors="replace")
        if "402 Payment Required" in testo_log:
            registra("STOP: l'API ha risposto 402 (credito esaurito); archiviare questa run")
            return 4
        senza_avvio = senza_avvio + 1 if "non ha avviato una compilazione" in testo_log else 0
        if senza_avvio >= 2:
            registra("STOP: due run di fila senza avvio della compilazione (credito o API)")
            return 4
    registra(f"fine: spesi {speso():.3f} USD")
    return 0


if __name__ == "__main__":
    sys.exit(main())
