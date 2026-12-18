"""Misure separate del protocollo, ricavate dagli esiti campo per campo.

Il protocollo del caso non vuole un solo numero: chiede di riportare a parte i
testi da fonte, i testi dettati dall'utente, le preferenze, i checkbox e i
vuoti. Qui gli esiti di campi.valuta vengono raggruppati per tipo,
provenienza e attesa (valore o vuoto), senza ID scritti a mano, così la stessa
funzione vale per altri casi con lo stesso schema di gold.

Gli errori critici riconoscibili dai soli esiti sono contati in automatico;
quelli che richiedono un giudizio (persona sbagliata, carica storica, REA
scambiato per Registro Imprese, spiegazioni nei campi) finiscono in un elenco
da rivedere a mano.
"""

POSITIVI = {"corretto", "errato", "mancante"}

# (tipo, provenienza o None per tutte, attesa positiva, chiave, nome della misura)
GRUPPI = (
    ("testo", "SOURCE", True, "testi_source", "Testi da fonte"),
    ("testo", "USER", True, "testi_user", "Testi dettati dall'utente"),
    ("preferenze", None, True, "preferenze_sel", "Preferenze da selezionare"),
    ("preferenze", None, False, "preferenze_vuote", "Preferenze da lasciare vuote"),
    ("checkbox", None, True, "checkbox_sel", "Checkbox da selezionare"),
    ("checkbox", None, False, "checkbox_vuote", "Checkbox da lasciare vuote"),
    ("testo", None, False, "testi_vuoti", "Testi da lasciare vuoti"),
)
_PROVENIENZE_VUOTI = {"FORM+USER": "rami non applicabili", "USER": "righe USER inutilizzate",
                      "FORM": "a mano fuori prova"}


def _gruppo(righe: list[dict], tipo: str, provenienza: str | None, positivo: bool) -> list[dict]:
    # Le destinazioni «not_scored» del gold non entrano in nessuna misura.
    return [r for r in righe if r["tipo"] == tipo and r["esito"] != "non_valutato"
            and (provenienza is None or r["provenienza"] == provenienza)
            and (r["esito"] in POSITIVI) == positivo]


def _conta(righe: list[dict]) -> dict:
    conti = {e: 0 for e in ("corretto", "errato", "mancante", "indebito", "vuoto_corretto")}
    for r in righe:
        conti[r["esito"]] += 1
    return conti


def misure(righe: list[dict]) -> dict:
    """Una voce per misura: totale, riusciti (valore giusto o vuoto rispettato) ed esiti."""
    risultato = {}
    for tipo, provenienza, positivo, chiave, nome in GRUPPI:
        gruppo = _gruppo(righe, tipo, provenienza, positivo)
        if not gruppo:
            continue
        conti = _conta(gruppo)
        voce = {"nome": nome, "totale": len(gruppo),
                "riusciti": conti["corretto"] if positivo else conti["vuoto_corretto"],
                "esiti": {k: v for k, v in conti.items() if v}}
        if tipo == "testo" and not positivo:
            voce["per_motivo"] = {
                _PROVENIENZE_VUOTI.get(p, p): {
                    "totale": len(sub := [r for r in gruppo if r["provenienza"] == p]),
                    "riusciti": sum(1 for r in sub if r["esito"] == "vuoto_corretto")}
                for p in sorted({r["provenienza"] for r in gruppo})}
        risultato[chiave] = voce
    return risultato


# Provenienze delle destinazioni da lasciare vuote nei gold V1, ognuna con colonne proprie.
PROVENIENZE_VUOTI = ("SOURCE_GAP", "NO_DECISION", "FORM", "FORM+USER", "USER_GROUP_EFFECT")


def colonna(provenienza: str) -> str:
    """Nome di colonna della provenienza: SOURCE_GAP → source_gap, FORM+USER → form_user."""
    return provenienza.casefold().replace("+", "_")


def vuoti(righe: list[dict]) -> dict:
    """Destinazioni che il gold vuole vuote (testi e checkbox): rispettate e indebite.

    Totale e per provenienza; le provenienze fuori da PROVENIENZE_VUOTI vanno in «altre».
    «Rispettati» = rimasti vuoti; «indebiti» = il sistema vi ha scritto un valore o una X.
    """
    negativi = [r for r in righe if r["esito"] in {"vuoto_corretto", "indebito"}]

    def conta(gruppo):
        return {"totale": len(gruppo),
                "rispettati": sum(1 for r in gruppo if r["esito"] == "vuoto_corretto"),
                "indebiti": sum(1 for r in gruppo if r["esito"] == "indebito")}

    per = {colonna(p): conta([r for r in negativi if r["provenienza"] == p])
           for p in PROVENIENZE_VUOTI}
    per["altre"] = conta([r for r in negativi if r["provenienza"] not in PROVENIENZE_VUOTI])
    return {**conta(negativi), "per_provenienza": per}


def _sospetto(riga: dict) -> str:
    """Indizio, non giudizio: un valore molto più lungo dell'atteso può essere una spiegazione."""
    sistema, atteso = str(riga["sistema"] or ""), str(riga["atteso"] or "")
    if riga["tipo"] == "testo" and len(sistema) > 80 and len(sistema) > 2 * len(atteso):
        return "testo lungo: possibile spiegazione nel campo"
    return ""


def errori_critici(righe: list[dict]) -> dict:
    """Errori critici del protocollo che si vedono dagli esiti, più l'elenco da rivedere."""
    indebiti = [r for r in righe if r["esito"] == "indebito"]
    firma = [r for r in indebiti if "firma" in (r["etichetta"] or "").casefold()]
    automatici = {
        "valori in rami esclusi": [r["gold_id"] for r in indebiti
                                   if r["tipo"] == "testo" and r["provenienza"] == "FORM+USER"],
        "preferenze o attestazioni non richieste": [
            r["gold_id"] for r in indebiti if r["tipo"] in {"preferenze", "checkbox"}],
        "firma compilata": [r["gold_id"] for r in firma],
        "altri testi dove andava il vuoto": [
            r["gold_id"] for r in indebiti if r["tipo"] == "testo"
            and r["provenienza"] != "FORM+USER" and r not in firma],
    }
    da_rivedere = [{
        "gold_id": r["gold_id"], "catalogo": r["catalogo"], "etichetta": r["etichetta"],
        "esito": r["esito"], "atteso": r["atteso"], "sistema": r["sistema"],
        "solo_maiuscole": r.get("solo_maiuscole", False), "indizio": _sospetto(r),
        "errore_critico": "", "nota": "",
    } for r in righe if r["esito"] in {"errato", "indebito"}]
    return {"automatici": automatici,
            "totale_automatici": sum(len(v) for v in automatici.values()),
            "da_rivedere": da_rivedere}


CATEGORIE_REVISIONE = (
    "persona sbagliata", "carica storica", "REA scambiato per Registro Imprese",
    "spiegazione nel campo", "etichetta persa", "altro", "nessuno",
)
