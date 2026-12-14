"""Testo dei paragrafi di un DOCX nell'ordine del corpo, tabelle comprese.

I checkbox Word (content control w14) diventano un simbolo che riflette lo stato
salvato nel file, non il glifo disegnato: ☒ selezionato, ☐ non selezionato.
"""

import re
import zipfile
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
SELEZIONATO, NON_SELEZIONATO = "☒", "☐"
SEGNAPOSTO = "⟨vuoto⟩"

# Righe di trattini bassi, puntini o caratteri «…» usati come spazio da riempire.
_SEGNAPOSTO = re.compile(r"_{2,}|[.…]{3,}|…{2,}")


def _q(tag: str, ns: str = W) -> str:
    return f"{{{ns}}}{tag}"


_SALTA = {_q("p"), _q("del"), _q("Fallback", MC)}


def _stato_checkbox(sdt) -> str | None:
    checkbox = sdt.find(f"{_q('sdtPr')}/{_q('checkbox', W14)}")
    if checkbox is None:
        return None
    checked = checkbox.find(_q("checked", W14))
    valore = checked.get(_q("val", W14)) if checked is not None else "0"
    return SELEZIONATO if valore in {"1", "true", "on"} else NON_SELEZIONATO


def _testo(paragrafo) -> str:
    parti: list[str] = []

    def visita(nodo) -> None:
        for figlio in nodo:
            tag = figlio.tag
            if not isinstance(tag, str) or tag in _SALTA:
                continue  # paragrafi annidati, revisioni cancellate, copie di fallback
            if tag == _q("sdt"):
                stato = _stato_checkbox(figlio)
                if stato is not None:
                    parti.append(stato)
                    continue
            if tag == _q("t"):
                parti.append(figlio.text or "")
            elif tag == _q("tab"):
                parti.append("\t")
            elif tag in {_q("br"), _q("cr")}:
                parti.append("\n")
            visita(figlio)

    visita(paragrafo)
    return "".join(parti)


def paragrafi(percorso: str | Path) -> list[str]:
    """Testo grezzo di ogni paragrafo del corpo, celle di tabella comprese."""
    with zipfile.ZipFile(percorso) as archivio:
        radice = etree.fromstring(archivio.read("word/document.xml"))
    corpo = radice.find(_q("body"))
    fallback = _q("Fallback", MC)
    return [_testo(p) for p in corpo.iter(_q("p"))
            if not any(antenato.tag == fallback for antenato in p.iterancestors())]


def normalizza(testo: str) -> str:
    """Spazi compressi e ogni segnaposto ridotto a un solo simbolo.

    Senza questa regola un segnaposto di 30 trattini varrebbe 30 parole uguali
    nel BLEU, e il punteggio dipenderebbe dalla lunghezza delle linee del modulo.
    """
    return " ".join(_SEGNAPOSTO.sub(f" {SEGNAPOSTO} ", testo).split())
