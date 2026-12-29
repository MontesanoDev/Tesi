"""RAGAS sulle risposte salvate, con DeepSeek come giudice. Gira nell'ambiente con RAGAS.

Lo lancia `esegui.py giudice`. Una riga per domanda, configurazione e metrica, salvata subito;
i valori già presenti non si ricalcolano. Prompt di RAGAS originali, in inglese.
"""

import asyncio
import json
import math
import os
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ["RAGAS_DO_NOT_TRACK"] = "true"  # Nessun dato di utilizzo a terzi.

from langchain_core.callbacks import BaseCallbackHandler  # noqa: E402
from langchain_ollama import OllamaEmbeddings  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from ragas import SingleTurnSample  # noqa: E402
from ragas.embeddings import LangchainEmbeddingsWrapper  # noqa: E402
from ragas.llms import LangchainLLMWrapper  # noqa: E402
from ragas.metrics import (  # noqa: E402
    Faithfulness,
    LLMContextPrecisionWithReference,
    LLMContextRecall,
    ResponseRelevancy,
)

INSIEME = 10
ATTESA = 300


class Uso(BaseCallbackHandler):
    def __init__(self):
        self.input = self.cache = self.output = self.chiamate = 0

    def on_llm_end(self, response, **_):
        for scelte in response.generations:
            uso = getattr(scelte[0].message, "usage_metadata", None) or {}
            self.chiamate += 1
            self.input += uso.get("input_tokens", 0)
            self.output += uso.get("output_tokens", 0)
            self.cache += (uso.get("input_token_details") or {}).get("cache_read", 0) or 0


def modello():
    # Un'istanza per metrica: RAGAS cambia la temperatura dell'istanza a ogni chiamata.
    return LangchainLLMWrapper(ChatOpenAI(
        model=os.environ["DEEPSEEK_MODEL"], base_url=os.environ["DEEPSEEK_BASE_URL"],
        api_key=os.environ["DEEPSEEK_API_KEY"], max_tokens=4096, timeout=120, max_retries=3,
        extra_body={"thinking": {"type": "disabled"}}), bypass_n=True)


def metriche():
    vettori = LangchainEmbeddingsWrapper(OllamaEmbeddings(model="bge-m3"))
    return {"faithfulness": Faithfulness(llm=modello()),
            "answer_relevancy": ResponseRelevancy(llm=modello(), embeddings=vettori),
            "context_precision": LLMContextPrecisionWithReference(llm=modello()),
            "context_recall": LLMContextRecall(llm=modello())}


async def main(uscita, domande, budget, tariffe):
    uscita = Path(uscita)
    file = uscita / "ragas.jsonl"
    attese = {d["id"]: d for d in map(json.loads, Path(domande).read_text("utf-8").splitlines())}
    risposte = [json.loads(r) for r in (uscita / "risposte.jsonl").read_text("utf-8").splitlines()]
    fatti = {(r["id"], r["configurazione"], r["metrica"])
             for r in map(json.loads, file.read_text("utf-8").splitlines())} \
        if file.exists() else set()
    speso, semaforo, calcoli = 0.0, asyncio.Semaphore(INSIEME), metriche()

    async def uno(r, nome):
        nonlocal speso
        async with semaforo:
            if speso >= budget:
                return
            campione = SingleTurnSample(
                user_input=r["domanda"], response=r["risposta"] or "",
                retrieved_contexts=[c["content"] for c in r["contesti"]],
                reference=attese[r["id"]]["risposta_attesa"])
            uso, errore, inizio = Uso(), None, time.perf_counter()
            try:
                valore = float(await calcoli[nome].single_turn_ascore(
                    campione, callbacks=[uso], timeout=ATTESA))
            except Exception as exc:  # noqa: BLE001 - un valore mancante si dichiara
                valore, errore = math.nan, f"{type(exc).__name__}: {str(exc)[:200]}"
            costo = ((uso.input - uso.cache) * tariffe["input_miss"]
                     + uso.cache * tariffe["input_hit"] + uso.output * tariffe["output"]) / 1e6
            speso += costo
            riga = {"id": r["id"], "tipo": r["tipo"], "configurazione": r["configurazione"],
                    "metrica": nome, "valore": None if math.isnan(valore) else valore,
                    "errore": errore, "chiamate": uso.chiamate, "input": uso.input,
                    "cache": uso.cache, "output": uso.output, "costo_usd": round(costo, 6),
                    "secondi": round(time.perf_counter() - inizio, 1)}
            with file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(riga, ensure_ascii=False) + "\n")

    # Le senza-risposta si valutano a parte: non hanno un passaggio né una risposta attesa.
    await asyncio.gather(*(uno(r, m) for r in risposte if r["tipo"] != "senza-risposta"
                           for m in calcoli if (r["id"], r["configurazione"], m) not in fatti))
    if speso >= budget:
        raise SystemExit("Budget raggiunto: valori mancanti")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], float(sys.argv[3]), json.loads(sys.argv[4])))
