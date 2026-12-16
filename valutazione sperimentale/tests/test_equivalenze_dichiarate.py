from valutatore import campi


def _campo(regole, kind="text", label="campo"):
    return {"id": "x", "kind": kind, "label": label, "provenance": "SOURCE",
            "equivalences": {"whitespace": True, "dichiarate": regole}}


def test_alternativa_dichiarata():
    campo = _campo({"alternative": ["Lecce"]})
    assert campi.equivalenti("Lecce", "Lecce (LE)", campo) == "alternativa dichiarata"
    assert campi.equivalenti("Bari", "Lecce (LE)", campo) is None


def test_ordine_libero_e_parola_facoltativa():
    campo = _campo({"ordine_libero": True, "parole_facoltative": ["Italia"]})
    atteso = "Via Giovanni Amendola 172/C, 70126 Bari (BA)"
    assert campi.equivalenti("70126 Bari (BA), Via Giovanni Amendola 172/C, Italia", atteso,
                             campo) == "ordine libero"
    assert campi.equivalenti("Via Amedeo 24, 70126 Bari (BA)", atteso, campo) is None
    # Le maiuscole contano anche qui.
    assert campi.equivalenti("via giovanni amendola 172/C, 70126 Bari (BA)", atteso,
                             campo) is None


def test_stesse_cifre_con_prefisso_facoltativo():
    campo = _campo({"solo_cifre": True, "prefissi_facoltativi": ["39"]})
    assert campi.equivalenti("080 0002040", "+39 080 000 2040", campo) == "stesse cifre"
    assert campi.equivalenti("+39 080 000 2041", "+39 080 000 2040", campo) is None


def test_checkbox_dei_gold_sul_catalogo():
    gold = {"fields": [
        {"id": "p1.cb0", "kind": "checkbox", "label": "a", "provenance": "USER",
         "expected": {"action": "set_boolean", "value": True}},
        {"id": "p2.cb0", "kind": "checkbox", "label": "b", "provenance": "NO_DECISION",
         "expected": {"action": "set_boolean", "value": False}},
        {"id": "p3.s0", "kind": "text", "label": "nato a", "provenance": "SOURCE",
         "expected": {"action": "write", "value": "Lecce (LE)"}},
    ]}
    allineamento = {"campi": {"p1.cb0": "p1.cb0", "p2.cb0": "p2.cb0", "p3.s0": "p3.s0"},
                    "checkbox_iniziali": {"p1.cb0": False, "p2.cb0": False}}
    report = {"schema_version": 7, "fields": [{"cell_id": "p3.s0", "written_value": "Lecce"}],
              "checkbox_values": {"p1.cb0": True, "p2.cb0": True}}
    equivalenze = {"campi": {"p3.s0": {"alternative": ["Lecce"]}}}
    esito = campi.valuta(gold, allineamento, report, equivalenze)
    assert [r["esito"] for r in esito["campi"]] == ["corretto", "indebito", "corretto"]
    assert esito["campi"][1]["tipo"] == "checkbox"
    # Senza il file delle equivalenze «Lecce» resta un errore.
    senza = campi.valuta(gold, allineamento, report)
    assert senza["campi"][2]["esito"] == "errato"


# Errata V1.3: persona attesa con tutte e sole le sue attività; titoli, ordine, connettivi liberi.
# Nomi e attività inventati per il test.

def _designazione(voci):
    return _campo({"designazione": voci}, label="Professionisti incaricati")


def test_designazione_di_una_persona():
    campo = _designazione([{"persona": "Carla Russo", "attivita": ["rilievi topografici",
                                                                     "collaudo"]}])
    atteso = "Geom. Carla Russo — rilievi topografici e collaudo."
    for scritto in ["Carla Russo per rilievi topografici e collaudo",
                    "Collaudo e rilievi topografici: Geom. Carla Russo",
                    "Carla Russo anche del collaudo e dei rilievi topografici"]:
        assert campi.equivalenti(scritto, atteso, campo) == "designazione", scritto
    for scritto in ["Carla Russo",                                      # attività mancante
                    "Carla Russo per rilievi topografici",              # attività mancante
                    "Carla Russo per rilievi topografici, collaudo e direzione lavori",  # in più
                    "Carla Rossi per rilievi topografici e collaudo",   # persona diversa
                    "carla russo per rilievi topografici e collaudo"]:  # il nome resta com'è
        assert campi.equivalenti(scritto, atteso, campo) is None, scritto


def test_designazione_di_piu_persone_con_le_proprie_attivita():
    campo = _designazione([
        {"persona": "Carla Russo", "attivita": ["rilievi topografici"]},
        {"persona": "Marco Villa", "attivita": ["impianti elettrici", "collaudo"]}])
    atteso = ("Geom. Carla Russo — rilievi topografici; Ing. Marco Villa — impianti elettrici "
              "e collaudo.")
    for scritto in ["Carla Russo per rilievi topografici, Marco Villa per impianti elettrici "
                    "e collaudo",
                    "Marco Villa: collaudo e impianti elettrici; Carla Russo: rilievi topografici",
                    "rilievi topografici: Carla Russo; impianti elettrici e collaudo: Marco Villa"]:
        assert campi.equivalenti(scritto, atteso, campo) == "designazione", scritto
    for scritto in ["Carla Russo per impianti elettrici e collaudo, Marco Villa per rilievi "
                    "topografici",                                      # attività scambiate
                    "Carla Russo per rilievi topografici",              # persona mancante
                    "Carla Russo per rilievi topografici, Marco Villa per impianti elettrici"]:
        assert campi.equivalenti(scritto, atteso, campo) is None, scritto
