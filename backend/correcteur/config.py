"""Configuration par variables d'environnement (documentées dans .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .auth import AuthSettings


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "oui", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _secret(name: str) -> str:
    """Lit un secret depuis NAME ou depuis le fichier désigné par NAME_FILE (secrets Docker)."""
    path = os.environ.get(f"{name}_FILE")
    if path and Path(path).is_file():
        return Path(path).read_text(encoding="utf-8").strip()
    return os.environ.get(name, "").strip()


@dataclass(frozen=True)
class Settings:
    languagetool_url: str = field(default_factory=lambda: os.environ.get("LANGUAGETOOL_URL", "http://languagetool:8010"))
    grammalecte_url: str = field(default_factory=lambda: os.environ.get("GRAMMALECTE_URL", "http://grammalecte:8080"))
    languagetool_enabled: bool = field(default_factory=lambda: _bool("LANGUAGETOOL_ENABLED", True))
    grammalecte_enabled: bool = field(default_factory=lambda: _bool("GRAMMALECTE_ENABLED", True))
    engine_timeout_s: float = field(default_factory=lambda: float(os.environ.get("ENGINE_TIMEOUT_S", "60")))
    max_text_chars: int = field(default_factory=lambda: _int("MAX_TEXT_CHARS", 500_000))
    chunk_chars: int = field(default_factory=lambda: _int("CHUNK_CHARS", 20_000))
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("DATA_DIR", "/data")))
    work_dir: Path = field(default_factory=lambda: Path(os.environ.get("WORK_DIR", "/work")))
    admin_token: str = field(default_factory=lambda: _secret("ADMIN_TOKEN"))
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 50))
    max_concurrent_jobs: int = field(default_factory=lambda: _int("MAX_CONCURRENT_JOBS", 2))
    job_retention_minutes: int = field(default_factory=lambda: _int("JOB_RETENTION_MINUTES", 60))
    job_timeout_s: int = field(default_factory=lambda: _int("JOB_TIMEOUT_S", 900))
    converter_enabled: bool = field(default_factory=lambda: _bool("CONVERTER_ENABLED", False))
    converter_url: str = field(default_factory=lambda: os.environ.get("CONVERTER_URL", "http://convertisseur:8090"))
    converter_timeout_s: float = field(default_factory=lambda: float(os.environ.get("CONVERTER_TIMEOUT_S", "240")))
    ocr_enabled: bool = field(default_factory=lambda: _bool("OCR_ENABLED", True))
    ocr_lang: str = field(default_factory=lambda: os.environ.get("OCR_LANG", "fra"))
    ocr_max_pages: int = field(default_factory=lambda: _int("OCR_MAX_PAGES", 50))
    ocr_dpi: int = field(default_factory=lambda: _int("OCR_DPI", 300))
    # Orientation, redressement et contraste corrigés avant la lecture.
    ocr_preprocess: bool = field(default_factory=lambda: _bool("OCR_PRETRAITEMENT", True))
    # Images des PDF à texte natif et images intégrées aux documents bureautiques.
    ocr_images: bool = field(default_factory=lambda: _bool("OCR_IMAGES", True))
    # Lexique facultatif (définitions, antonymes) construit par scripts/construire-lexique.py.
    lexique_path: Path = field(default_factory=lambda: Path(os.environ.get("LEXIQUE_PATH",
                                                                         "/lexique/lexique-fr.sqlite")))
    auth: AuthSettings = field(default_factory=AuthSettings)
    # Relecture facultative par modèle de langue local (service « ia », ADR 0008) ; vide = désactivée.
    ia_url: str = field(default_factory=lambda: os.environ.get("IA_URL", "").rstrip("/"))
    ia_timeout_s: float = field(default_factory=lambda: float(os.environ.get("IA_TIMEOUT_S", "180")))
    ia_max_chars: int = field(default_factory=lambda: _int("IA_MAX_CARACTERES", 3000))
    # Confinement Landlock du sous-processus documentaire : auto (si le noyau le permet), requis, desactive.
    sandbox_confinement: str = field(default_factory=lambda: os.environ.get("SANDBOX_CONFINEMENT", "auto"))

    @property
    def ocr_active(self) -> bool:
        """OCR activé et réellement utilisable (Tesseract et données de langue présents)."""
        from .documents.ocr import available

        return self.ocr_enabled and available(self.ocr_lang)
    instance_name: str = field(default_factory=lambda: os.environ.get("INSTANCE_NAME", "Correcteur"))
    theme: str = field(default_factory=lambda: os.environ.get("UI_THEME", "dsfr"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
