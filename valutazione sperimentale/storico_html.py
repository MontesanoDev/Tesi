"""Vista HTML autonoma dello storico, leggibile anche senza connessione."""

from collections import defaultdict
from html import escape
from math import isfinite

STILI = """
:root {
  color-scheme: light dark;
  --sfondo: light-dark(#f5f7fb, #141922);
  --pannello: light-dark(#fff, #1d2634);
  --testo: light-dark(#182539, #edf2fb);
  --secondario: light-dark(#536179, #b0bfd5);
  --bordo: light-dark(#dce3ee, #35455b);
  --barra: light-dark(#205cb1, #79b4ff);
  font: 16px/1.5 system-ui, sans-serif;
}
* { box-sizing: border-box; }
body { background: var(--sfondo); color: var(--testo); margin: 0; }
main { max-width: 76rem; margin: auto; padding: clamp(1rem, 4vw, 3rem); }
header, section { margin-block-end: 2rem; }
h1 { margin: 0 0 .4rem; font-size: clamp(1.7rem, 4vw, 2.7rem); line-height: 1.15; }
h2 { font-size: 1.3rem; margin: 0 0 .35rem; }
h3, p { margin: 0; }
.sommario, small { color: var(--secondario); }
.pannello { background: var(--pannello); border: 1px solid var(--bordo);
  border-radius: .8rem; padding: clamp(.85rem, 2vw, 1.35rem); }
.griglia { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr));
  gap: 1rem; margin-top: .75rem; }
.gruppo + .gruppo { margin-top: 1rem; }
.barra { display: grid; gap: .25rem; margin: .8rem 0 0; }
.barra label { display: flex; justify-content: space-between; gap: 1ch; }
.barra output, td { font-variant-numeric: tabular-nums; }
meter { width: 100%; height: 1rem; appearance: none; background: transparent; }
meter::-webkit-meter-bar { background: var(--sfondo); border: 0; border-radius: 1em; }
meter::-webkit-meter-optimum-value { background: var(--barra); border-radius: 1em; }
meter::-moz-meter-bar { background: var(--barra); border-radius: 1em; }
.tabella { overflow-x: auto; margin-top: .75rem; }
table { width: 100%; border-collapse: collapse; text-align: left; }
th, td { padding: .65rem; border-bottom: 1px solid var(--bordo); vertical-align: top; }
th { font-size: .88rem; font-weight: 650; }
.numeri { text-align: right; white-space: nowrap; }
.timestamp { white-space: nowrap; }
details { margin-top: .35rem; max-width: 32rem; }
summary { color: var(--secondario); cursor: pointer; }
"""

QUALITA = (("bleu", "BLEU", 100, 2), ("f1", "F1", 1, 3))


def valore(riga, colonna):
    try:
        dato = float(riga.get(colonna, ""))
    except ValueError:
        return None
    return dato if isfinite(dato) and dato >= 0 else None


def etichetta(riga):
    return riga.get("et_valutazione") or riga["sessione"][:8]


def grafico(righe, colonna, titolo, massimo, decimali, numero, prefisso):
    barre = []
    for indice, riga in enumerate(righe):
        dato = valore(riga, colonna)
        if dato is None:
            continue
        ident = f"{prefisso}-{indice}"
        nome = escape(etichetta(riga))
        parziale = " · parziale" if colonna == "token_totali" and (
            riga.get("token_completi") == "no") else ""
        barre.append(
            f'<div class="barra"><label for="{ident}"><span>{nome}</span>'
            f'<output>{numero(dato, decimali)}{parziale}</output></label>'
            f'<meter id="{ident}" min="0" max="{massimo}" value="{dato}"></meter></div>'
        )
    limite = f'<small>Scala da 0 a {numero(massimo, decimali)}</small>'
    contenuto = "".join(barre) or '<p class="sommario">Nessun dato.</p>'
    return f'<div class="pannello"><h3>{titolo}</h3>{limite}{contenuto}</div>'


def cronologia(righe, numero):
    elementi = []
    for riga in righe:
        esito = riga.get("et_esito_tecnico", "").replace("_", " ") or riga["esito"]
        chiave = escape(etichetta(riga))
        nota = escape(riga.get("nota", ""))
        dettagli = f"<details><summary>Nota</summary>{nota}</details>" if nota else ""
        dati = (
            f'<th scope="row">{chiave}<br><small>{escape(riga["serie"])}</small></th>',
            f'<td><span class="timestamp">{escape(riga["inizio"][:16].replace("T", " "))}</span>'
            f'<br><small>{escape(riga["caso"])}</small></td>',
            f'<td>{escape(riga.get("modello") or "—")}</td>',
            f'<td>{escape(esito)}{dettagli}</td>',
            f'<td class="numeri">{numero(valore(riga, "bleu"), 2)}</td>',
            f'<td class="numeri">{numero(valore(riga, "f1"), 3)}</td>',
        )
        elementi.append(f"<tr>{''.join(dati)}</tr>")
    return (
        '<div class="tabella"><table><thead><tr><th>Prova</th><th>Avvio e caso</th>'
        '<th>Modello</th><th>Esito</th><th class="numeri">BLEU</th><th class="numeri">F1</th>'
        f"</tr></thead><tbody>{''.join(elementi)}</tbody></table></div>"
    )


def documento(righe, numero):
    gruppi = defaultdict(list)
    for riga in righe:
        if riga["esito"] == "esportata" and any(valore(riga, k) is not None for k, *_ in QUALITA):
            gruppi[riga["caso"], riga.get("et_tipo_prova") or "tipo non indicato"].append(riga)

    qualita = []
    for indice, ((caso, tipo), prove) in enumerate(gruppi.items()):
        grafici = "".join(grafico(prove, k, nome, limite, decimali, numero, f"q{indice}-{k}")
                          for k, nome, limite, decimali in QUALITA)
        qualita.append(f'<div class="gruppo"><h3>{escape(caso)} · {escape(tipo)}</h3>'
                       f'<div class="griglia">{grafici}</div></div>')

    risorse = []
    for campo, titolo, decimali in (
        ("secondi_totali", "Durata (s)", 1), ("token_totali", "Token registrati", 0)
    ):
        massimo = max((valore(r, campo) or 0 for r in righe), default=0) or 1
        risorse.append(grafico(righe, campo, titolo, massimo, decimali, numero, campo))

    completate = sum(riga["esito"] == "esportata" for riga in righe)
    qualita_html = "".join(qualita) or '<p class="sommario">Nessuna valutazione con metriche.</p>'
    return f"""<!doctype html>
<html lang="it">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Storico delle valutazioni</title><style>{STILI}</style></head>
<body><main>
<header><h1>Storico delle valutazioni</h1>
<p class="sommario">{len(righe)} prove · {completate} con export · {len(righe) - completate}
 senza export</p></header>
<section><h2>Evoluzione della qualità</h2>{qualita_html}</section>
<section><h2>Tempi e consumi</h2><div class="griglia">{''.join(risorse)}</div></section>
<section><h2>Cronologia</h2>{cronologia(righe, numero)}</section>
</main></body></html>
"""
