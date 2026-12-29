"""Misure della chat RAG, su esempi a mano."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rag"))
import misure  # noqa: E402


def frammento(n, testo, file="a.pdf"):
    return {"chunk_id": n, "source_name": file, "content": testo}


def test_il_passaggio_si_cerca_senza_spazi_ne_asterischi():
    fonte = {"file": "a.pdf", "passaggio": "Fax:** 080 1"}
    corpo = [frammento(1, "**Fax:**\n 080   1"), frammento(2, "Fax: 080 2"),
             frammento(3, "Fax: 080 1", "b.pdf")]
    assert misure.rilevanti(fonte, corpo) == ({1, 3}, "letterale")


def test_ottanta_per_cento_solo_se_il_documento_non_ha_il_passaggio_intero():
    fonte = {"file": "a.pdf", "passaggio": "uno due tre quattro cinque"}
    spezzato = [frammento(1, "uno due tre - quattro"), frammento(2, "uno due tre"),
                frammento(3, "uno due tre quattro", "b.pdf")]
    assert misure.rilevanti(fonte, spezzato) == ({1}, "80%")
    assert misure.rilevanti(fonte, [*spezzato, frammento(4, fonte["passaggio"])]) == (
        {4}, "letterale")
    assert misure.rilevanti(fonte, [frammento(2, "uno")]) == (set(), "nessuno")
    # I token contano con le ripetizioni.
    assert misure.quota("no no no no si", "no si") == pytest.approx(0.4)


def test_esito_con_uno_e_con_due_passaggi():
    assert misure.rango({7, 9}, [1, 9, 7]) == 2
    assert misure.rango({7}, [*range(100, 110), 7]) is None
    uno = misure.esito([2])
    assert (uno["recall@1"], uno["recall@3"], uno["MRR"]) == (0, 1, 0.5)
    due = misure.esito([1, 4])
    assert (due["recall@3"], due["recall@5"], due["MRR"]) == (0, 1, 0.25)
    assert (due["passaggi@1"], due["passaggi@5"]) == (0.5, 1)
    manca = misure.esito([1, None])
    assert (manca["recall@10"], manca["MRR"], manca["passaggi@10"]) == (0, 0, 0.5)


def test_bootstrap_e_scelta_del_confronto():
    assert misure.bootstrap([1.0] * 20, n=200) == (1, 1, 1)
    media, basso, alto = misure.bootstrap([1.0, -1.0] * 20, n=2000)
    assert media == 0 and basso < 0 < alto
    assert misure.bootstrap([0.0, 1.0] * 9, n=500) == misure.bootstrap([0.0, 1.0] * 9, n=500)
    per = {"bm25": [{"recall@1": 1, "MRR": 0.5}], "denso": [{"recall@1": 1, "MRR": 0.9}]}
    assert misure.migliore(per, "recall@1", ("bm25", "denso")) == "denso"
