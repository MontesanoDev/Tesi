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
