"""Conversion des formats historiques (DOC, XLS, PPT, RTF) par le service « convertisseur ».

Le document est converti au format moderne correspondant avant toute extraction ; le fichier
corrigé est livré dans ce format moderne (jamais reconverti), ce qui est signalé à l'utilisateur.
Le service de conversion (LibreOffice) tourne dans un conteneur séparé, sans réseau sortant.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from .base import DocumentError

# format d'origine → (format moderne, libellé)
LEGACY: dict[str, tuple[str, str]] = {
    "doc": ("docx", "Word 97-2003 (DOC)"),
    "rtf": ("docx", "RTF"),
    "xls": ("xlsx", "Excel 97-2003 (XLS)"),
    "ppt": ("pptx", "PowerPoint 97-2003 (PPT)"),
}
EXTENSIONS = {"doc": (".doc", ".dot"), "rtf": (".rtf",), "xls": (".xls", ".xlt"), "ppt": (".ppt", ".pot", ".pps")}


def conversion_warning(source: str) -> dict:
    target, label = LEGACY[source]
    return {
        "code": "conversion",
        "message": (f"Document au format {label} converti en {target.upper()} par LibreOffice avant analyse : le "
                    f"fichier corrigé est fourni au format {target.upper()}. La conversion peut modifier certains "
                    "éléments (mise en page, objets, champs) : vérifiez le document obtenu."),
        "level": "avertissement",
    }


def describe_legacy() -> list[dict]:
    return [{"id": src, "label": label, "extensions": list(EXTENSIONS[src]), "reinjection": True,
             "converted_to": target,
             "limitations": [(f"Converti en {target.upper()} par LibreOffice ; le fichier corrigé est au format "
                              f"{target.upper()}."), "La conversion peut modifier la mise en page et certains objets."]}
            for src, (target, label) in LEGACY.items()]


async def convert(url: str, src: Path, dest: Path, target: str, timeout: float) -> None:
    """Envoie ``src`` au convertisseur et écrit le résultat dans ``dest``. Aucun contenu n'est journalisé."""
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=timeout) as client:
            r = await client.post(f"{url.rstrip('/')}/convert", params={"vers": target}, content=src.read_bytes(),
                                  headers={"Content-Type": "application/octet-stream"})
    except httpx.HTTPError as exc:
        raise DocumentError("Le service de conversion des anciens formats est indisponible.") from exc
    if r.status_code == 422:
        raise DocumentError("Le document n’a pas pu être converti (fichier endommagé ou protégé par mot de passe).")
    if r.status_code != 200 or not r.content:
        raise DocumentError("Le service de conversion des anciens formats a échoué.")
    dest.write_bytes(r.content)
