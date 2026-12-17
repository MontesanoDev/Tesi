"""Rapporto delle run di sviluppo (15–16 dicembre 2026): v4-misurato, rilascio/v6, rilascio/v6.1.

Legge uno o più storici rivalutati (rivaluta.py) e, per ogni run, i file del valutatore
(campi.json, dialogo.json) ed esecuzione.json/dialogo-operatore.json. La versione del motore
è il nome della serie senza «sviluppo-» (v4, v6, v6.1). Scrive nella cartella --uscita
(predefinita analisi/sviluppo-2026-12-15/):

- gruppi.md, gruppi.csv: F1 per gruppo di campi (casi/gruppi-campi.json), versione e caso.
  F1 micro dalle TP/FP/FN sommate sulle run; media ± ds della F1 per run dove definita;
- designazioni.md: per i campi di designazione, il testo scritto confrontato con la voce del
  copione: «alla lettera» (pezzo letterale della voce, senza frammenti), «parafrasato» (non è
  un pezzo letterale della voce), «con frammenti» (contiene parole della voce che non stanno
  nel valore atteso, oltre a «per» ed «e»: per esempio «anche dell'»), «vuoto»;
- dialogo.md: turni dopo la richiesta iniziale (export compreso), risposte rifiutate (turni
  in cui il sistema dice di non aver registrato o applicato una parte della risposta),
  ripetizioni e argomenti del copione mai chiesti;
- costi.md: costo (sistema e operatore), token e secondi per run, per versione e caso;
- f1.md: F1 con equivalenze e F1 rigorosa per versione e caso (media ± ds sulle run
  esportate) e differenze fra versioni della F1 media con IC 95% (bootstrap percentile, 10.000
  ricampionamenti delle run di ciascuna versione, seme 20261211; macro sui casi comuni);
- scelta.md (con --scelta A B): la regola di scelta di v6-finale di PIANO.md applicata;
- apertura.md: run che si aprono richiedendo una decisione già data nella richiesta iniziale.
  Si leggono le domande strutturate della prima sintesi del sistema (dialogue/*/result.json
  della sessione, la prima in ordine di tempo). Una domanda di applicabilità, scelta o valore
  è «già data» se la sua chiave è fra le ricevute del registro iniziale della stessa run
  (initial-decisions*/result.json: registrata e poi chiesta di nuovo), o se la sua clausola è
  una di quelle che il registro ha registrato dalla richiesta in un'altra run dello stesso
  caso (dichiarata ma non colta), o se è una condizione derivata dal backend («derived_from»
  nell'audit della sessione, per esempio i dati sopra le opzioni di qualità) da una condizione
  registrata. «Aperta»: chiesta come scelta aperta; «proposta»: chiesta
  come già indicata («Hai indicato …», v6.1). Sono elencate anche le prime righe di ogni
  apertura, perché la v4 spesso nomina la stessa decisione in prosa senza una domanda.

Dalla cartella «valutazione sperimentale»:

    uv run python laboratorio/rapporto_sviluppo.py [--storico storico-sviluppo-v1.1.csv]
    uv run python laboratorio/rapporto_sviluppo.py --equivalenze V1.3 \
        --storico storico-sviluppo-v1.3.csv storico-sviluppo-2026-12-16-v1.3.csv \
        --uscita analisi/sviluppo-2026-12-16
"""

import argparse
import csv
import json
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
USCITA = CARTELLA / "analisi" / "sviluppo-2026-12-15"
ORDINE = ["v4", "v6", "v6.1", "v6.2"]
GRUPPI = ["firmatario", "societa", "ruoli", "designazioni", "caselle", "luogo_data", "altro"]
CONTEGGI = {"corretto": ("tp",), "errato": ("fp", "fn"), "mancante": ("fn",),
            "indebito": ("fp",), "vuoto_corretto": ()}
RIFIUTI = ("Non ho registrato questa parte del messaggio", "Non ho applicato questa indicazione",
           "Non ho usato la risposta su", "Non è chiaro quale campo",
           "Non ho individuato una destinazione pertinente", "Non ho modificato i valori",
           "Non ho modificato i dati")
CONNETTIVI = {"per", "e"}


def _num(valore):
    try:
        return float(valore)
    except (TypeError, ValueError):
        return None


def _f(valore, cifre=3) -> str:
    return "–" if valore is None else f"{valore:.{cifre}f}"


def _media_ds(valori: list[float], cifre=3) -> str:
    if not valori:
        return "–"
    ds = statistics.stdev(valori) if len(valori) > 1 else None
    return f"{_f(statistics.fmean(valori), cifre)} ± {_f(ds, cifre)}"


def _f1(tp: int, fp: int, fn: int):
    return 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None


def _parole(testo: str) -> list[str]:
    testo = unicodedata.normalize("NFKC", testo or "").casefold().replace("’", "'")
    return re.findall(r"\w+", testo)


def _cartella_valutazione(riga: dict) -> Path:
    base = CARTELLA / (riga.get("valutazione") or f"{riga['cartella']}/valutazione")
    trovati = list(base.glob("*/campi.json"))
    if len(trovati) != 1:
        raise SystemExit(f"{base}: {len(trovati)} campi.json")
    return trovati[0].parent


def versioni(righe: list[dict]) -> list[str]:
    presenti = {r["versione"] for r in righe}
    return [v for v in ORDINE if v in presenti] + sorted(presenti - set(ORDINE))


def del_caso(mappa: dict, caso: str) -> dict:
    """Gruppi del caso; una variante («-solo-bando») ha i campi del caso di partenza."""
    return (mappa["casi"].get(caso) or mappa["casi"][caso.removesuffix("-solo-bando")])["campi"]


def leggi(storici: list[Path], equivalenze: str = "V1.1") -> list[dict]:
    righe = []
    for storico in storici:
        with storico.open(newline="", encoding="utf-8") as f:
            righe += [r for r in csv.DictReader(f)
                      if r.get("gold_equivalenze") in (equivalenze, "")]
    for r in righe:
        r["versione"] = r["serie"].removeprefix("sviluppo-")
        r["esecuzione"] = json.loads(
            (CARTELLA / r["cartella"] / "esecuzione.json").read_text(encoding="utf-8"))
        operatore = CARTELLA / r["cartella"] / "dialogo-operatore.json"
        r["operatore"] = json.loads(operatore.read_text(encoding="utf-8")) \
            if operatore.is_file() else []
        if r.get("esito") == "esportata":
            cartella = _cartella_valutazione(r)
            r["campi"] = json.loads((cartella / "campi.json").read_text(encoding="utf-8"))
            r["dialogo"] = json.loads((cartella / "dialogo.json").read_text(encoding="utf-8"))
    return righe


def gruppi(righe: list[dict], mappa: dict) -> tuple[str, list[dict]]:
    casi = list(dict.fromkeys(r["caso"] for r in righe))
    conti = defaultdict(Counter)
    per_run = defaultdict(list)
    for r in righe:
        if "campi" not in r:
            continue
        campi_caso = del_caso(mappa, r["caso"])
        run = defaultdict(Counter)
        for campo in r["campi"]["campi"]:
            gruppo = campi_caso[campo["catalogo"]]
            for chiave in CONTEGGI[campo["esito"]]:
                run[gruppo][chiave] += 1
            run[gruppo]["campi"] += 1
        for gruppo, c in run.items():
            for chiave in (r["caso"], "tutti"):
                conti[(r["versione"], gruppo, chiave)].update(c)
            if (f1 := _f1(c["tp"], c["fp"], c["fn"])) is not None:
                per_run[(r["versione"], gruppo, r["caso"])].append(f1)
    righe_csv = []
    tabella = ["| Gruppo | Versione | " + " | ".join(casi) + " | tutti (micro) |",
               "|" + "---|" * (len(casi) + 3)]
    for gruppo in GRUPPI:
        for versione in versioni(righe):
            celle = []
            for caso in [*casi, "tutti"]:
                c = conti.get((versione, gruppo, caso))
                if not c:
                    celle.append("·")
                    continue
                f1 = _f1(c["tp"], c["fp"], c["fn"])
                serie = per_run.get((versione, gruppo, caso), [])
                righe_csv.append({"gruppo": gruppo, "versione": versione, "caso": caso,
                                  "tp": c["tp"], "fp": c["fp"], "fn": c["fn"],
                                  "f1_micro": "" if f1 is None else round(f1, 4),
                                  "f1_run_media": round(statistics.fmean(serie), 4)
                                  if serie else "",
                                  "f1_run_ds": round(statistics.stdev(serie), 4)
                                  if len(serie) > 1 else ""})
                cella = _f(f1) if f1 is not None else "n.d."
                if caso != "tutti" and len(serie) > 1:
                    cella += f" (± {statistics.stdev(serie):.2f})"
                celle.append(cella)
            if any(c != "·" for c in celle):
                tabella.append(f"| {gruppo} | {versione} | " + " | ".join(celle) + " |")
    testo = ("# F1 per gruppo di campi\n\nF1 micro sulle run esportate (TP/FP/FN sommati); tra "
             "parentesi la deviazione standard della F1 per run. «n.d.»: nessun valore atteso "
             "né scritto nel gruppo (solo vuoti rispettati). «·»: il caso non ha campi del "
             "gruppo. Gruppi: casi/gruppi-campi.json (laboratorio/gruppi_campi.py).\n\n"
             + "\n".join(tabella) + "\n")
    return testo, righe_csv


def classifica_designazione(scritto: str | None, voce: str, atteso: str) -> str:
    if not (scritto or "").strip():
        return "vuoto"
    parole = _parole(scritto)
    frammenti = sorted(set(p for p in parole
                           if p in set(_parole(voce)) and p not in set(_parole(atteso))
                           and p not in CONNETTIVI))
    if frammenti:
        return "con frammenti: " + " ".join(frammenti)
    letterale = " ".join(parole) in " ".join(_parole(voce))
    return "alla lettera" if letterale else "parafrasato"


def designazioni(righe: list[dict], mappa: dict) -> str:
    testo = ["# Designazioni", "",
             "Campi del gruppo «designazioni» con un valore atteso, run esportate. Confronto "
             "con la voce «designazioni» del copione del caso.", ""]
    for caso in dict.fromkeys(r["caso"] for r in righe):
        ids = [cid for cid, g in del_caso(mappa, caso).items() if g == "designazioni"]
        sel_caso = [r for r in righe if r["caso"] == caso and "campi" in r]
        if not ids or not sel_caso:
            continue
        radice = CARTELLA / "gold-benchmark" / caso.removesuffix("-solo-bando")
        copione = json.loads((radice / "risposte-user.json").read_text(encoding="utf-8"))
        voce = next((v["answer"] for v in copione.get("answers", [])
                     if v["id"] == "designazioni"), "")
        testo += [f"## {caso}", "", "| Versione | Campo | Alla lettera | Parafrasato | "
                  "Con frammenti | Vuoto | Corretto (equivalenze) |",
                  "|---|---|---|---|---|---|---|"]
        esempi = Counter()
        for versione in versioni(righe):
            for cid in ids:
                classi, corretti = Counter(), 0
                for r in sel_caso:
                    if r["versione"] != versione:
                        continue
                    campo = next(c for c in r["campi"]["campi"] if c["catalogo"] == cid)
                    if campo["esito"] == "vuoto_corretto" and not campo["sistema"]:
                        continue
                    classe = classifica_designazione(campo["sistema"], voce,
                                                     campo["atteso"] or "")
                    classi[classe.split(":")[0]] += 1
                    corretti += campo["esito"] == "corretto"
                    if campo["sistema"]:
                        esempi[(versione, cid, classe, campo["sistema"])] += 1
                if classi:
                    testo.append(f"| {versione} | {cid} | {classi['alla lettera']} | "
                                 f"{classi['parafrasato']} | {classi['con frammenti']} | "
                                 f"{classi['vuoto']} | {corretti} |")
        testo += ["", "Testi scritti (volte):", ""]
        for (versione, cid, classe, valore), n in sorted(esempi.items()):
            testo.append(f"- {versione} {cid} ×{n}, {classe}: «{valore}»")
        testo.append("")
    return "\n".join(testo) + "\n"


def dialogo(righe: list[dict]) -> str:
    testo = ["# Dialogo", "",
             "Turni: messaggi dell'operatore dopo la richiesta iniziale, export compreso. "
             "Rifiutate: turni in cui il sistema dichiara di non aver registrato o applicato "
             "una parte della risposta (" + "; ".join(f"«{m}»" for m in RIFIUTI) + "). "
             "Ripetizioni: voci del copione inviate più di una volta (il sistema ha richiesto "
             "lo stesso argomento). Mai chiesti: voci-risposta del copione mai inviate, con il "
             "numero di run.", "",
             "| Caso | Versione | Run | Turni medi ± ds | Turni con rifiuto (totale) | "
             "Ripetizioni (totale) | Senza export | Argomenti mai chiesti (run) |",
             "|---|---|---|---|---|---|---|---|"]
    for caso in dict.fromkeys(r["caso"] for r in righe):
        for versione in versioni(righe):
            sel = [r for r in righe if r["caso"] == caso and r["versione"] == versione]
            if not sel:
                continue
            turni = [len(r["operatore"]) - 1 for r in sel if r["operatore"]]
            rifiuti = sum(1 for r in sel for t in r["operatore"][1:]
                          if any(m in (t.get("sistema") or "") for m in RIFIUTI))
            ripetizioni = sum(len(r["dialogo"]["ripetizioni"]) for r in sel if "dialogo" in r)
            mai = Counter(a for r in sel if "dialogo" in r
                          for a in r["dialogo"]["argomenti_mancanti"])
            senza = sum(1 for r in sel if r.get("esito") != "esportata")
            testo.append(f"| {caso} | {versione} | {len(sel)} | {_media_ds(turni, 1)} | "
                         f"{rifiuti} | {ripetizioni} | {senza} | "
                         + (", ".join(f"{a} ({n})" for a, n in mai.most_common()) or "–")
                         + " |")
    return "\n".join(testo) + "\n"


def costi(righe: list[dict]) -> str:
    testo = ["# Costi e tempi", "",
             "Costo del sistema stimato dai token (tariffe DeepSeek di punta in esecuzione.json; "
             "la chat è contata tutta come input senza cache); operatore a parte. Secondi: "
             "durata della sessione (analisi, dialogo, operatore).", "",
             "| Versione | Caso | Run | $ sistema ± ds | $ operatore (media) | Token ± ds | "
             "Secondi ± ds |", "|---|---|---|---|---|---|---|"]
    casi = list(dict.fromkeys(r["caso"] for r in righe))
    for versione in versioni(righe):
        for caso in [*casi, "tutti"]:
            sel = [r for r in righe if r["versione"] == versione
                   and (caso == "tutti" or r["caso"] == caso)]
            if not sel:
                continue
            def valori(k, sel=sel):
                return [v for r in sel if (v := _num(r.get(k))) is not None]
            operatore = [(r["esecuzione"].get("operatore") or {}).get("costo_usd") or 0
                         for r in sel]
            testo.append(f"| {versione} | {caso} | {len(sel)} | "
                         f"{_media_ds(valori('costo_usd'), 4)} | "
                         f"{_f(statistics.fmean(operatore), 4)} | "
                         f"{_media_ds(valori('token_totali'), 0)} | "
                         f"{_media_ds(valori('secondi_totali'), 0)} |")
    totale = sum(_num(r.get("costo_usd")) or 0 for r in righe) + sum(
        (r["esecuzione"].get("operatore") or {}).get("costo_usd") or 0 for r in righe)
    testo += ["", f"Spesa complessiva stimata: {totale:.2f} USD su {len(righe)} run."]
    return "\n".join(testo) + "\n"


RICAMPIONAMENTI, SEME = 10_000, 20261211


def _media_ricampionata(rng, valori: list[float]) -> float:
    return statistics.fmean(rng.choice(valori) for _ in valori)


def differenza(a: dict[str, list[float]], b: dict[str, list[float]]):
    """F1 media di b meno a, macro sui casi comuni, con IC 95% bootstrap percentile."""
    import random

    casi = [c for c in a if a[c] and b.get(c)]
    if not casi:
        return None
    rng = random.Random(SEME)
    stima = statistics.fmean(statistics.fmean(b[c]) - statistics.fmean(a[c]) for c in casi)
    serie = sorted(statistics.fmean(_media_ricampionata(rng, b[c]) - _media_ricampionata(rng, a[c])
                                    for c in casi) for _ in range(RICAMPIONAMENTI))
    return stima, serie[int(0.025 * RICAMPIONAMENTI)], serie[int(0.975 * RICAMPIONAMENTI) - 1]


def f1_e_differenze(righe: list[dict]) -> str:
    casi = list(dict.fromkeys(r["caso"] for r in righe))
    elenco = versioni(righe)
    valori = defaultdict(lambda: defaultdict(list))
    rigorose = defaultdict(lambda: defaultdict(list))
    senza = Counter()
    for r in righe:
        if r.get("esito") != "esportata" or _num(r.get("f1")) is None:
            senza[(r["versione"], r["caso"])] += 1
            continue
        valori[r["versione"]][r["caso"]].append(_num(r["f1"]))
        rigorose[r["versione"]][r["caso"]].append(_num(r.get("f1_rigoroso")) or 0.0)
    testo = ["# F1 per versione e caso", "",
             "Media ± deviazione standard sulle run esportate; tra parentesi le run senza export. "
             "F1 rigorosa: uguaglianza dopo la compressione degli spazi, senza equivalenze.", "",
             "| Caso | " + " | ".join(f"{v} F1 | {v} F1 rigorosa" for v in elenco) + " |",
             "|---|" + "---|---|" * len(elenco)]
    for caso in casi:
        celle = []
        for v in elenco:
            serie, strette = valori[v].get(caso, []), rigorose[v].get(caso, [])
            extra = f" (+{senza[(v, caso)]} senza export)" if senza[(v, caso)] else ""
            if not serie and not senza[(v, caso)]:
                celle += ["·", "·"]
                continue
            celle += [(_media_ds(serie) if serie else "–") + f" [n={len(serie)}]{extra}",
                      _media_ds(strette) if strette else "–"]
        testo.append(f"| {caso} | " + " | ".join(celle) + " |")
    testo += ["", "## Differenze della F1 media", "",
              f"Bootstrap percentile, {RICAMPIONAMENTI} ricampionamenti delle run di ciascuna "
              f"versione, seme {SEME}. Macro: media delle differenze sui casi esportati da "
              "entrambe le versioni.", "",
              "| Confronto | Caso | Differenza | IC 95% |", "|---|---|---|---|"]
    coppie = [(x, y) for i, x in enumerate(elenco) for y in elenco[i + 1:]]
    for x, y in coppie:
        for caso in [*casi, "macro"]:
            if caso == "macro":
                esito = differenza(valori[x], valori[y])
            elif valori[x].get(caso) and valori[y].get(caso):
                esito = differenza({caso: valori[x][caso]}, {caso: valori[y][caso]})
            else:
                continue
            if esito:
                stima, basso, alto = esito
                testo.append(f"| {y} − {x} | {caso} | {stima:+.3f} | {basso:+.3f} … {alto:+.3f} |")
    return "\n".join(testo) + "\n"


def scelta(righe: list[dict], a: str, b: str) -> str:
    """Regola di scelta di v6-finale fissata in PIANO.md (sezione 1-quater) prima delle run v6.2.

    Punti numerati come in PIANO.md (il punto 1 è la misura):
    2. F1 macro sui casi esportati da entrambe le versioni; differenza b − a con IC 95%
       bootstrap (come in f1.md); se l'IC non contiene lo zero vince la F1 macro più alta;
    3. altrimenti meno valori indebiti (media per run sulle run esportate di quei casi);
    4. a parità, la deviazione standard media più bassa (media sui casi della ds della F1).
    """
    f1, indebiti = defaultdict(lambda: defaultdict(list)), defaultdict(list)
    for r in righe:
        if r.get("esito") == "esportata" and _num(r.get("f1")) is not None:
            f1[r["versione"]][r["caso"]].append(_num(r["f1"]))
    casi = [c for c in f1[a] if f1[b].get(c)]
    for r in righe:
        if r["versione"] in (a, b) and r["caso"] in casi and r.get("esito") == "esportata":
            indebiti[r["versione"]].append(_num(r.get("indebiti")) or 0.0)
    stima, basso, alto = differenza({c: f1[a][c] for c in casi}, {c: f1[b][c] for c in casi})
    misure = {v: {"macro": statistics.fmean(statistics.fmean(f1[v][c]) for c in casi),
                  "indebiti": statistics.fmean(indebiti[v]) if indebiti[v] else 0.0,
                  "ds": statistics.fmean(statistics.stdev(f1[v][c]) if len(f1[v][c]) > 1
                                         else 0.0 for c in casi)} for v in (a, b)}
    if basso > 0 or alto < 0:
        vince, motivo = (b if stima > 0 else a), (
            f"l'IC della differenza ({basso:+.3f} … {alto:+.3f}) non contiene lo zero: vince "
            "la F1 macro più alta (punto 2)")
    elif misure[a]["indebiti"] != misure[b]["indebiti"]:
        vince = min((a, b), key=lambda v: misure[v]["indebiti"])
        motivo = (f"l'IC della differenza ({basso:+.3f} … {alto:+.3f}) contiene lo zero: vince "
                  "la versione con meno valori indebiti (punto 3)")
    elif misure[a]["ds"] != misure[b]["ds"]:
        vince = min((a, b), key=lambda v: misure[v]["ds"])
        motivo = (f"l'IC della differenza ({basso:+.3f} … {alto:+.3f}) contiene lo zero e gli "
                  "indebiti sono pari: vince la deviazione standard media più bassa (punto 4)")
    else:
        vince, motivo = None, "parità su tutti e tre i criteri: la regola non decide"
    testo = ["# Scelta di v6-finale", "",
             f"Regola di PIANO.md (sezione 1-quater), fissata prima delle run. Casi: "
             f"{', '.join(casi)}.", "",
             "| Versione | F1 macro | Indebiti per run | Ds media della F1 |", "|---|---|---|---|"]
    testo += [f"| {v} | {m['macro']:.3f} | {m['indebiti']:.2f} | {m['ds']:.3f} |"
              for v, m in misure.items()]
    testo += ["", f"Differenza {b} − {a} della F1 macro: {stima:+.3f} (IC 95% {basso:+.3f} … "
              f"{alto:+.3f}).", "", f"**Esito: {vince or 'nessuna'}** — {motivo}."]
    return "\n".join(testo) + "\n"


def _testo(valore) -> str:
    return " ".join(_parole(str(valore or "")))


def _sessione(r: dict) -> Path | None:
    dati = Path(r["esecuzione"].get("dati") or "")
    trovati = sorted(dati.glob("uploads/*/_global_compilations/*/*/audit.json"))
    return trovati[0].parent if trovati else None


def _registrate(base: Path) -> dict:
    accettate = {}
    for f in sorted(base.glob("initial-decisions*/result.json")):
        accettate.update(json.loads(f.read_text(encoding="utf-8")).get("accepted", {}))
    return accettate


def _clausola(chiave: str, voce: dict) -> str:
    """Testo della clausola (applicabilità) o dell'etichetta (scelta) di una ricevuta o domanda."""
    if chiave.startswith("condition:"):
        testo = voce.get("condition") or voce.get("question", "").removeprefix(
            "Condizione del modulo: ")
    elif chiave.startswith("choice:"):
        testo = voce.get("label") or ""
    else:
        return ""
    return _testo(testo)


def apertura(righe: list[dict]) -> tuple[str, Counter]:
    sessioni = {id(r): _sessione(r) for r in righe}
    note = defaultdict(set)  # caso -> clausole registrate dalla richiesta in qualche run
    for r in righe:
        if base := sessioni[id(r)]:
            for chiave, voce in _registrate(base).items():
                if clausola := _clausola(chiave, voce):
                    note[r["caso"]].add((chiave.split(":")[0], clausola))
    conti = Counter()
    dettagli = []
    for r in righe:
        base = sessioni[id(r)]
        risultati = sorted(base.glob("dialogue/*/result.json"),
                           key=lambda f: f.stat().st_mtime) if base else []
        prima = json.loads(risultati[0].read_text(encoding="utf-8")) if risultati else {}
        registrate = _registrate(base) if base else {}
        audit = next((json.loads(f.read_text(encoding="utf-8")) for f in (
            base / "effective-audit.json", base / "audit.json") if f.is_file()), {}) if base else {}
        origine = {k: c.get("derived_from") for k, c in (audit.get("conditions") or {}).items()
                   if c.get("derived_from")}
        trovate = []
        for slot in (prima.get("question") or {}).get("slots", []):
            chiave = slot.get("key", "")
            if slot.get("kind") not in {"applicability", "choice", "value"}:
                continue
            motivo = "registrata in questa run" if chiave in registrate or any(
                k in registrate for k in ("condition:" + c for c in slot.get("condition_ids", [])))\
                else ""
            clausola = _clausola(chiave, slot)
            if not motivo and clausola and (chiave.split(":")[0], clausola) in note[r["caso"]]:
                motivo = "registrata in un'altra run"
            derivate = [origine.get(c) for c in slot.get("condition_ids")
                        or [chiave.removeprefix("condition:")]]
            if not motivo and any(d and "condition:" + d in registrate for d in derivate):
                motivo = "derivata da una condizione registrata"
            if motivo:
                modo = "proposta" if slot.get("question", "").startswith("Hai indicato") \
                    else "aperta"
                trovate.append((modo, f"[{motivo}] " + slot.get("question", "")))
        modo = ("proposta" if trovate and all(m == "proposta" for m, _ in trovate)
                else "aperta" if trovate else "no")
        conti[(r["versione"], r["caso"], modo)] += 1
        conti[(r["versione"], "tutti", modo)] += 1
        primo = (r["operatore"][1].get("messaggio_sistema") if len(r["operatore"]) > 1
                 else "") or ""
        righe_primo = [x for x in primo.splitlines() if x.strip()][1:3]
        dettagli.append((r["versione"], r["caso"], r["run"], modo,
                         trovate[0][1] if trovate else "", " / ".join(righe_primo)))
    testo = ["# Apertura del dialogo", "",
             "Run che si aprono richiedendo una decisione già data nella richiesta iniziale "
             "(regola nella docstring di laboratorio/rapporto_sviluppo.py). «Aperta»: chiesta "
             "come scelta aperta; «proposta»: chiesta come già indicata, da confermare (v6.1). "
             "Solo domande strutturate del primo turno: una decisione nominata in prosa senza "
             "domanda (frequente in v4) non conta, ed è visibile nelle prime righe.", "",
             "| Versione | Caso | Run | Aperta | Proposta | Nessuna |", "|---|---|---|---|---|---|"]
    casi = list(dict.fromkeys(r["caso"] for r in righe))
    for versione in versioni(righe):
        for caso in [*casi, "tutti"]:
            n = sum(conti[(versione, caso, m)] for m in ("aperta", "proposta", "no"))
            if n:
                testo.append(f"| {versione} | {caso} | {n} | {conti[(versione, caso, 'aperta')]} "
                             f"| {conti[(versione, caso, 'proposta')]} "
                             f"| {conti[(versione, caso, 'no')]} |")
    testo += ["", "## Prime domande", "", "| Versione | Caso | Run | Esito | Domanda già data | "
              "Prime righe del sistema |", "|---|---|---|---|---|---|"]
    for versione, caso, run, modo, domanda, primo in sorted(
            dettagli, key=lambda d: (ORDINE.index(d[0]) if d[0] in ORDINE else 9, d[1],
                                     int(d[2]))):
        pulito = lambda t: t.replace("|", "/")[:220]  # noqa: E731
        testo.append(f"| {versione} | {caso} | {run} | {modo} | {pulito(domanda)} | "
                     f"{pulito(primo)} |")
    return "\n".join(testo) + "\n", conti


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--storico", nargs="+", default=[str(CARTELLA / "storico-sviluppo-v1.1.csv")])
    p.add_argument("--equivalenze", default="V1.1")
    p.add_argument("--uscita", default=str(USCITA))
    p.add_argument("--scelta", nargs=2, metavar=("A", "B"),
                   help="applica la regola di scelta di v6-finale tra le versioni A e B")
    a = p.parse_args(argv)
    righe = leggi([Path(x) for x in a.storico], a.equivalenze)
    uscita = Path(a.uscita)
    mappa = json.loads((CARTELLA / "casi" / "gruppi-campi.json").read_text(encoding="utf-8"))
    uscita.mkdir(parents=True, exist_ok=True)
    testo_gruppi, righe_gruppi = gruppi(righe, mappa)
    (uscita / "gruppi.md").write_text(testo_gruppi, encoding="utf-8")
    with (uscita / "gruppi.csv").open("w", newline="", encoding="utf-8") as f:
        scrittore = csv.DictWriter(f, fieldnames=list(righe_gruppi[0]))
        scrittore.writeheader()
        scrittore.writerows(righe_gruppi)
    (uscita / "designazioni.md").write_text(designazioni(righe, mappa), encoding="utf-8")
    (uscita / "dialogo.md").write_text(dialogo(righe), encoding="utf-8")
    (uscita / "costi.md").write_text(costi(righe), encoding="utf-8")
    (uscita / "apertura.md").write_text(apertura(righe)[0], encoding="utf-8")
    (uscita / "f1.md").write_text(f1_e_differenze(righe), encoding="utf-8")
    if a.scelta:
        (uscita / "scelta.md").write_text(scelta(righe, *a.scelta), encoding="utf-8")
    print(f"{len(righe)} run → {uscita}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
