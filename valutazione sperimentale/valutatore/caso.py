"""Caso di valutazione: modulo originale, gold e regole, con controllo degli hash."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


def sha256(percorso: Path) -> str:
    return hashlib.sha256(Path(percorso).read_bytes()).hexdigest()


@dataclass
class Caso:
    id: str
    radice: Path
    originale: Path
    manuale: Path
    gold_json: Path
    sha_originale: str
    marcatori: tuple[str, ...]
    progetto: dict
    manifest: dict
    allineamento: dict | None = None
    copione: Path | None = None
    richiesta_iniziale: Path | None = None
    equivalenze: dict | None = None
    sha_gold: str = ""


class CasoNonValido(Exception):
    pass


def carica_equivalenze(percorso: Path, sha_gold: str) -> dict:
    """Alternative accettate dichiarate dal gold, fissate prima delle esecuzioni.

    «versione» assente vale V1 (i file scritti prima dell'errata V1.1).
    """
    equivalenze = json.loads(Path(percorso).read_text("utf-8"))
    if equivalenze["gold_json_sha256"] != sha_gold:
        raise CasoNonValido("le equivalenze sono state scritte per un gold diverso")
    return {**equivalenze, "versione": equivalenze.get("versione", "V1"),
            "file": Path(percorso).name, "sha256": sha256(percorso)}


def carica(percorso: str | Path) -> Caso:
    """Legge il caso e verifica che i materiali congelati non siano cambiati."""
    percorso = Path(percorso).resolve()
    dati = json.loads(percorso.read_text(encoding="utf-8"))
    radice = (percorso.parent / dati["radice"]).resolve()
    manifest = json.loads((radice / dati["manifest"]).read_text(encoding="utf-8"))
    alterati = [nome for nome, atteso in manifest["files"].items()
                if not (radice / nome).is_file() or sha256(radice / nome) != atteso]
    if alterati:
        raise CasoNonValido(f"materiali del caso diversi dal manifest: {', '.join(alterati)}")
    allineamento = None
    if dati.get("allineamento") and (percorso.parent / dati["allineamento"]).is_file():
        allineamento = json.loads((percorso.parent / dati["allineamento"]).read_text("utf-8"))
        attesi = {"originale": manifest["files"][dati["originale"]],
                  "gold_json": manifest["files"][dati["gold_json"]]}
        if allineamento["sha256"] != attesi:
            raise CasoNonValido("l'allineamento gold/catalogo è stato fatto su materiali diversi")
    equivalenze = None
    if dati.get("equivalenze"):
        equivalenze = carica_equivalenze(percorso.parent / dati["equivalenze"],
                                         manifest["files"][dati["gold_json"]])
    return Caso(
        id=dati["id"],
        radice=radice,
        originale=radice / dati["originale"],
        manuale=radice / dati["manuale"],
        gold_json=radice / dati["gold_json"],
        sha_originale=manifest["files"][dati["originale"]],
        marcatori=tuple(dati.get("marcatori_manuale", [])),
        progetto=dati.get("progetto", {}),
        manifest=manifest,
        allineamento=allineamento,
        copione=radice / dati["copione"] if dati.get("copione") else None,
        richiesta_iniziale=radice / manifest["initial_user"]
        if manifest.get("initial_user") else None,
        equivalenze=equivalenze,
        sha_gold=manifest["files"][dati["gold_json"]],
    )
