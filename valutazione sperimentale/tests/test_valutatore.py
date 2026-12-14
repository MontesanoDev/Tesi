import json
import zipfile
from pathlib import Path

import pytest

from valutatore import bleu
from valutatore.__main__ import main
from valutatore.caso import CasoNonValido, carica
from valutatore.docx_testo import SEGNAPOSTO, normalizza, paragrafi
from valutatore.sezioni import allinea, confronta

CASO = Path(__file__).resolve().parents[1] / "casi" / "minervino-v1.json"
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
W14 = 'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"'


def _checkbox(selezionato: bool) -> str:
    glifo = "☐"  # glifo volutamente incoerente: conta lo stato salvato
    return (f'<w:sdt><w:sdtPr><w14:checkbox><w14:checked w14:val="{int(selezionato)}"/>'
            f'</w14:checkbox></w:sdtPr><w:sdtContent><w:r><w:t>{glifo}</w:t></w:r>'
            f'</w:sdtContent></w:sdt>')


def _docx(percorso: Path, paragrafi_xml: list[str]) -> Path:
    corpo = "".join(f"<w:p>{p}</w:p>" for p in paragrafi_xml)
    xml = f'<w:document {W} {W14}><w:body>{corpo}</w:body></w:document>'
    with zipfile.ZipFile(percorso, "w") as archivio:
        archivio.writestr("word/document.xml", xml)
    return percorso


def _r(testo: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{testo}</w:t></w:r>'


def test_paragrafi_leggono_stato_checkbox_e_tabelle(tmp_path):
    xml = [_r("Titolo"), _checkbox(True) + _r(" opzione A"), _checkbox(False) + _r(" opzione B")]
    percorso = _docx(tmp_path / "a.docx", xml)
    assert paragrafi(percorso) == ["Titolo", "☒ opzione A", "☐ opzione B"]


def test_normalizza_riduce_ogni_segnaposto_a_un_simbolo():
    assert normalizza("Il sottoscritto ______, nato a ……… (__)") == (
        f"Il sottoscritto {SEGNAPOSTO} , nato a {SEGNAPOSTO} ( {SEGNAPOSTO} )")
    assert normalizza("ecc… e basta") == "ecc… e basta"


def test_allinea_toglie_banner_e_marcatura_del_gold():
    originale = ["Intestazione", "", "Nome ____", "Fine"]
    generato = ["BOZZA NON VERIFICATA - NON FIRMARE", "Intestazione", "", "Nome Mario", "Fine"]
    gold = ["Intestazione", "GOLD SINTETICO", "Nome Mario", "Fine"]
    a = allinea(originale, generato, (r"^BOZZA NON VERIFICATA\b",))
    assert a.testi == ["Intestazione", "", "Nome Mario", "Fine"] and not a.anomalie
    b = allinea(originale, gold, (r"^GOLD SINTETICO",))
    assert b.testi == ["Intestazione", "", "Nome Mario", "Fine"]
    c = allinea(originale, ["Intestazione", "", "Nome Mario", "Paragrafo nuovo", "Fine"])
    assert c.testi[2] == "Nome Mario\nParagrafo nuovo" and c.anomalie


def test_bleu_estremi_e_inserimenti_fuori_gold():
    originale = ["Il sottoscritto ____ nato a ____", "Telefono ____", "Note ____"]
    manuale = ["Il sottoscritto Mario Rossi nato a Bari", "Telefono 080 123", "Note ____"]
    perfetto = bleu.valuta(confronta(originale, manuale, manuale))
    assert perfetto["sezioni"]["generato"]["bleu"] == 100
    assert perfetto["sezioni"]["guadagno"]["bleu"] == 1
    vuoto = bleu.valuta(confronta(originale, manuale, originale))
    assert vuoto["sezioni"]["guadagno"]["bleu"] == 0
    inventato = manuale[:2] + ["Note inventate dal modello"]
    r = bleu.valuta(confronta(originale, manuale, inventato))
    assert r["paragrafi_fuori_gold"] == 1
    assert r["sezioni"]["generato"]["bleu"] == 100      # la procedura base non lo vede
    assert r["estesa"]["generato"]["bleu"] < 100        # la variante estesa sì


def test_caso_minervino_integro_e_baseline(tmp_path):
    caso = carica(CASO)
    assert main(["bleu", "--caso", str(CASO), "--generato", str(caso.manuale),
                 "--uscita", str(tmp_path / "gold")]) == 0
    gold = json.loads((tmp_path / "gold" / "gold" / "bleu.json").read_text(encoding="utf-8"))
    assert gold["sezioni"]["generato"]["bleu"] == 100
    assert gold["sezioni"]["paragrafi"] == 32
    assert main(["bleu", "--caso", str(CASO), "--generato", str(caso.originale),
                 "--uscita", str(tmp_path / "vuoto")]) == 0
    vuoto = json.loads((tmp_path / "vuoto" / "modulo" / "bleu.json").read_text(encoding="utf-8"))
    assert vuoto["sezioni"]["guadagno"]["bleu"] == 0
    assert 0 < vuoto["sezioni"]["originale_baseline"]["bleu"] < 100


def test_caso_alterato_viene_rifiutato(tmp_path):
    radice = tmp_path / "caso"
    radice.mkdir()
    (radice / "manifest.json").write_text(json.dumps({"files": {"modulo.docx": "0" * 64}}))
    (radice / "modulo.docx").write_bytes(b"diverso")
    file_caso = tmp_path / "caso.json"
    file_caso.write_text(json.dumps({"id": "x", "radice": "caso", "manifest": "manifest.json",
                                     "originale": "modulo.docx", "manuale": "modulo.docx",
                                     "gold_json": "modulo.docx"}))
    with pytest.raises(CasoNonValido):
        carica(file_caso)
