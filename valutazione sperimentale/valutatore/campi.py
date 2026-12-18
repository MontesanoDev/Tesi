"""Precision, recall e F1 campo per campo, sui valori verificati della sessione.

I valori del sistema vengono dal report.json accanto a ogni bozza: per ogni ID
di catalogo il valore effettivamente scritto, più lo stato dei checkbox. Sono
i dati che hanno superato i controlli del backend, un passo prima del DOCX.
Il gold arriva da gold.json tramite l'allineamento congelato del caso.

Esiti per destinazione («positivo» = c'è un valore, una X o un checkbox selezionato):

| esito          | gold          | sistema               | conta come |
|----------------|---------------|-----------------------|------------|
| corretto       | valore        | stesso valore         | TP         |
| errato         | valore        | valore diverso        | FP + FN    |
| mancante       | valore        | vuoto                 | FN         |
| indebito       | vuoto         | valore                | FP         |
| vuoto_corretto | vuoto         | vuoto                 | non conta  |
| non_valutato   | not_scored    | qualsiasi             | non conta  |

«not_scored» (provenienza AMBIGUOUS nei gold del set di test): la destinazione è esclusa da
TP, FP e FN; ciò che il sistema vi ha scritto si riporta a parte, in «non_valutati».

Due modi di confronto: «rigoroso» (uguali dopo aver compresso gli spazi) e
«con equivalenze», che applica solo le equivalenze dichiarate dal gold.
"""

import re
from collections import Counter
from datetime import date

from valutatore.docx_testo import SEGNAPOSTO, normalizza

TP, FP, FN = "tp", "fp", "fn"
CONTEGGI = {"corretto": (TP,), "errato": (FP, FN), "mancante": (FN,),
            "indebito": (FP,), "vuoto_corretto": (), "non_valutato": ()}
NON_VALUTATO = "not_scored"
TIPI = {"text": "testo", "table_selection": "preferenze", "native_checkbox": "checkbox",
        "checkbox": "checkbox"}
# I gold costruiti sugli ID del catalogo chiamano «checkbox» i controlli Word nativi.
CHECKBOX = {"native_checkbox", "checkbox"}

# Equivalenze dichiarate nella policy del gold Minervino V1:
# «Spazi/titoli personali facoltativi; date equivalenti; Bari/BA solo nel campo
# provincia». Il protocollo aggiunge: testi dei professionisti senza imporre
# punteggiatura identica. Nessuna tolleranza su soggetto, ruolo, identificativi.
_TITOLO = re.compile(r"^(?:(?:ing|arch|dott|dott\.?ssa|geom|avv|prof|sig|sig\.?ra)\.?\s+)+",
                     re.IGNORECASE)
_MESI = {nome: i for i, nome in enumerate(
    ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
     "settembre", "ottobre", "novembre", "dicembre"], start=1)}
_DATA_NUMERI = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b")
_DATA_LETTERE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(_MESI) + r")\s+(\d{4})\b",
                           re.IGNORECASE)
_PROVINCE = {"bari": "BA", "lecce": "LE", "brindisi": "BR", "taranto": "TA", "foggia": "FG",
             "barletta-andria-trani": "BT"}
_PUNTEGGIATURA = re.compile(r"[^\w\s]")


def _spazi(testo: str) -> str:
    return " ".join(testo.split())


def vuoto(valore) -> bool:
    """Vuoto anche se contiene solo il segnaposto originale (policy del gold)."""
    if valore is None or valore is False:
        return True
    if valore is True:
        return False
    return normalizza(str(valore)).replace(SEGNAPOSTO, "").strip() == ""


def _date_iso(testo: str) -> str:
    def numeri(m):
        try:
            return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
        except ValueError:
            return m[0]

    def lettere(m):
        try:
            return date(int(m[3]), _MESI[m[2].lower()], int(m[1])).isoformat()
        except ValueError:
            return m[0]

    return _DATA_LETTERE.sub(lettere, _DATA_NUMERI.sub(numeri, testo))


_NOME_E_SIGLA = re.compile(r"^(.+?)\s*\(\s*([A-Za-z]{2})\s*\)$")


def _provincia(testo: str) -> str:
    """Nome o sigla della provincia ridotti alla sigla; «Bari (BA)» vale BA se coerenti."""
    pulito = testo.strip()
    if (coppia := _NOME_E_SIGLA.match(pulito)) and \
            _PROVINCE.get(coppia[1].strip().casefold()) == coppia[2].upper():
        return coppia[2].upper()
    pulito = pulito.strip("()").strip()
    return _PROVINCE.get(pulito.casefold(), pulito.upper() if len(pulito) == 2 else pulito)


_PAROLE = re.compile(r"[^\s,;]+")


def _parole(testo: str, facoltative: set[str]) -> Counter:
    """Parole del testo, senza parentesi esterne né le parole dichiarate facoltative."""
    parole = (p.strip("()") for p in _PAROLE.findall(testo))
    return Counter(p for p in parole if p and p not in facoltative and p not in "-–—")


def _cifre(testo: str, prefissi: list[str]) -> str:
    cifre = re.sub(r"\D", "", testo)
    for prefisso in prefissi:
        if cifre.startswith(prefisso):
            return cifre[len(prefisso):]
    return cifre


# Errata V1.3 (16 dicembre 2026): una designazione è corretta con la persona attesa e tutte e
# sole le sue attività; titoli, ordine e connettivi sono liberi. Connettivi: articoli,
# preposizioni semplici e articolate, congiunzioni e «anche». Il nome della persona conserva
# le maiuscole; attività e connettivi no, perché l'ordine libero sposta l'iniziale di frase.
_CONNETTIVI = frozenset("""
per e ed o od nonche nonché anche oltre sia che come quale quali di del dello della dei degli
delle dell a ad al allo alla ai agli alle all da dal dallo dalla dai dagli dalle dall in nel
nello nella nei negli nelle nell con su sul sullo sulla sui sugli sulle sull il lo la i gli
le l un uno una un'
""".split())
_TITOLI = frozenset({"ing", "arch", "dott", "dottssa", "dottoressa", "geom", "avv", "prof",
                     "sig", "sigra", "per", "ind", "p"})
_PAROLA = re.compile(r"[^\W_]+", re.UNICODE)


def _sequenza(testo: str) -> list[str]:
    return _PAROLA.findall(testo.replace("’", "'"))


def _trova(parole: list[str], cercate: list[str], usate: set[int], maiuscole: bool) -> bool:
    """Segna la prima occorrenza libera di `cercate` (parole consecutive) in `parole`."""
    def uguali(a, b):
        return a == b if maiuscole else a.casefold() == b.casefold()
    n = len(cercate)
    for i in range(len(parole) - n + 1):
        if not usate & set(range(i, i + n)) and all(
                uguali(parole[i + k], cercate[k]) for k in range(n)):
            usate.update(range(i, i + n))
            return True
    return False


def _connettivo(parola: str) -> bool:
    return parola.casefold() in _CONNETTIVI or parola.casefold().rstrip(".") in _TITOLI


def _designazione_esatta(parole: list[str], voce: dict) -> bool:
    usate: set[int] = set()
    if not _trova(parole, _sequenza(voce["persona"]), usate, maiuscole=True):
        return False
    if not all(_trova(parole, _sequenza(a), usate, maiuscole=False) for a in voce["attivita"]):
        return False
    return all(_connettivo(p) for i, p in enumerate(parole) if i not in usate)


def designazione(sistema: str, voci: list[dict]) -> bool:
    """Persone attese con tutte e sole le loro attività (errata V1.3).

    Con più persone il testo si divide per persona: dal nome al nome seguente, oppure (ordine
    libero) dal nome precedente al nome; ogni parte contiene la sua persona e tutte e sole
    le sue attività, il resto sono connettivi."""
    parole = _sequenza(sistema)
    if len(voci) == 1:
        return _designazione_esatta(parole, voci[0])
    posti = []
    for voce in voci:
        nome = _sequenza(voce["persona"])
        trovati = [i for i in range(len(parole) - len(nome) + 1)
                   if parole[i:i + len(nome)] == nome]
        if len(trovati) != 1:
            return False
        posti.append((trovati[0], trovati[0] + len(nome)))
    ordine = sorted(range(len(voci)), key=lambda k: posti[k][0])
    inizi = [posti[k][0] for k in ordine] + [len(parole)]
    fini = [0] + [posti[k][1] for k in ordine]
    nome_prima = all(_connettivo(p) for p in parole[:inizi[0]]) and all(
        _designazione_esatta(parole[inizi[j]:inizi[j + 1]], voci[k])
        for j, k in enumerate(ordine))
    nome_dopo = all(_connettivo(p) for p in parole[fini[-1]:]) and all(
        _designazione_esatta(parole[fini[j]:fini[j + 1]], voci[k])
        for j, k in enumerate(ordine))
    return nome_prima or nome_dopo


def dichiarate(sistema: str, atteso: str, campo: dict) -> str | None:
    """Alternative che il gold dichiara per il singolo campo (file delle equivalenze)."""
    regole = (campo.get("equivalences") or {}).get("dichiarate") or {}
    s = _spazi(sistema)
    if any(s == _spazi(alternativa) for alternativa in regole.get("alternative", [])):
        return "alternativa dichiarata"
    if regole.get("designazione") and designazione(s, regole["designazione"]):
        return "designazione"
    if regole.get("ordine_libero"):
        facoltative = set(regole.get("parole_facoltative", []))
        if _parole(s, facoltative) == _parole(_spazi(atteso), facoltative):
            return "ordine libero"
    if regole.get("solo_cifre"):
        prefissi = regole.get("prefissi_facoltativi", [])
        if _cifre(s, prefissi) and _cifre(s, prefissi) == _cifre(atteso, prefissi):
            return "stesse cifre"
    return None


def equivalenti(sistema: str, atteso: str, campo: dict) -> str | None:
    """Nome della regola che rende uguali i due valori, o None se diversi."""
    s, a = _spazi(sistema), _spazi(atteso)
    if s == a:
        return "identico"
    if regola := dichiarate(sistema, atteso, campo):
        return regola
    regole = []
    if (campo.get("equivalences") or {}).get("honorific_optional"):
        s, a = _TITOLO.sub("", s), _TITOLO.sub("", a)
        regole.append("titolo")
    if _date_iso(s) != s or _date_iso(a) != a:
        s, a = _date_iso(s), _date_iso(a)
        regole.append("data")
    if "provincia" in campo.get("label", "").casefold():
        s, a = _provincia(s), _provincia(a)
        regole.append("provincia")
    if campo.get("provenance") == "USER" and campo["kind"] == "text":
        s, a = _spazi(_PUNTEGGIATURA.sub(" ", s)), _spazi(_PUNTEGGIATURA.sub(" ", a))
        regole.append("punteggiatura")
    return "+".join(regole) if regole and s == a else None


def valori_sistema(report: dict, allineamento: dict) -> tuple[dict, dict]:
    if not isinstance(report.get("fields"), list) or report.get("schema_version", 0) < 7:
        raise ValueError(f"report.json non supportato (schema {report.get('schema_version')})")
    testi = {f["cell_id"]: f.get("written_value") for f in report["fields"]
             if not vuoto(f.get("written_value"))}
    checkbox = {**allineamento["checkbox_iniziali"], **(report.get("checkbox_values") or {})}
    return testi, checkbox


def _esito(campo: dict, sistema) -> tuple[str, str, str | None]:
    """(esito con equivalenze, esito rigoroso, regola applicata)."""
    azione, atteso = campo["expected"]["action"], campo["expected"].get("value")
    if azione == NON_VALUTATO:
        return "non_valutato", "non_valutato", None
    if campo["kind"] in CHECKBOX:
        positivo_gold, positivo_sis = bool(atteso), bool(sistema)
        if positivo_gold:
            esito = "corretto" if positivo_sis else "mancante"
        else:
            esito = "indebito" if positivo_sis else "vuoto_corretto"
        return esito, esito, None
    if azione == "leave_blank":
        esito = "vuoto_corretto" if vuoto(sistema) else "indebito"
        return esito, esito, None
    if vuoto(sistema):
        return "mancante", "mancante", None
    if campo["kind"] == "table_selection":  # write_x
        esito = "corretto" if _spazi(str(sistema)).upper() == "X" else "errato"
        return esito, esito, None
    rigoroso = "corretto" if _spazi(str(sistema)) == _spazi(atteso) else "errato"
    regola = equivalenti(str(sistema), atteso, campo)
    return ("corretto" if regola else "errato"), rigoroso, regola


def solo_maiuscole(sistema, atteso: str, campo: dict) -> bool:
    """Errato che diventerebbe corretto ignorando maiuscole e minuscole.

    Il gold non dichiara questa equivalenza: il caso resta errato e viene solo contato.
    """
    return equivalenti(str(sistema).casefold(), atteso.casefold(), campo) is not None


def _prf(conti: dict) -> dict:
    tp, fp, fn = conti[TP], conti[FP], conti[FN]
    # Precision non definita se il sistema non scrive nulla; F1 = 0 se non c'è
    # alcun corretto ma qualcosa era atteso o scritto; None solo senza positivi.
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None
    return {**conti, "precision": _arrotonda(p), "recall": _arrotonda(r), "f1": _arrotonda(f1)}


def _arrotonda(valore: float | None) -> float | None:
    return None if valore is None else round(valore, 4)


def _gruppo(righe: list[dict], chiave: str) -> dict:
    conti = {TP: 0, FP: 0, FN: 0}
    for riga in righe:
        for voce in CONTEGGI[riga[chiave]]:
            conti[voce] += 1
    return _prf(conti)


def valuta(gold: dict, allineamento: dict, report: dict,
           equivalenze: dict | None = None) -> dict:
    testi, checkbox = valori_sistema(report, allineamento)
    mappa = allineamento["campi"]
    extra = (equivalenze or {}).get("campi", {})
    righe = []
    for campo in gold["fields"]:
        if campo["id"] in extra:
            campo = {**campo, "equivalences": {**(campo.get("equivalences") or {}),
                                               "dichiarate": extra[campo["id"]]}}
        cid = mappa[campo["id"]]
        sistema = checkbox.get(cid, False) if campo["kind"] in CHECKBOX \
            else testi.get(cid)
        esito, rigoroso, regola = _esito(campo, sistema)
        atteso = campo["expected"].get("value")
        righe.append({
            "gold_id": campo["id"], "catalogo": cid, "tipo": TIPI[campo["kind"]],
            "provenienza": campo.get("provenance"), "etichetta": campo.get("label"),
            "atteso": atteso, "sistema": sistema,
            "esito": esito, "esito_rigoroso": rigoroso, "regola": regola,
            "solo_maiuscole": esito == "errato" and campo["kind"] == "text"
            and solo_maiuscole(sistema, atteso, campo),
        })
    fuori = sorted(set(testi) - set(mappa.values()))
    negativi = [r for r in righe if r["esito"] in {"indebito", "vuoto_corretto"}]
    per = {}
    for nome, chiave in (("tipo", "tipo"), ("provenienza", "provenienza")):
        per[nome] = {valore: _gruppo([r for r in righe if r[chiave] == valore], "esito")
                     for valore in sorted({r[chiave] for r in righe})}
    return {
        "con_equivalenze": _gruppo(righe, "esito"),
        "rigoroso": _gruppo(righe, "esito_rigoroso"),
        "esiti": {e: sum(1 for r in righe if r["esito"] == e) for e in CONTEGGI},
        "errati_solo_maiuscole": sum(1 for r in righe if r["solo_maiuscole"]),
        "inserimenti_indebiti": {"scritti": sum(1 for r in negativi if r["esito"] == "indebito"),
                                 "su_destinazioni_da_lasciare_vuote": len(negativi)},
        "per": per,
        "scritture_fuori_allineamento": fuori,
        "non_valutati": [{"gold_id": r["gold_id"], "catalogo": r["catalogo"],
                          "etichetta": r["etichetta"], "sistema": r["sistema"],
                          "scritto": not vuoto(r["sistema"])}
                         for r in righe if r["esito"] == "non_valutato"],
        "campi": righe,
    }
