"""Gestion des tâches documentaires : file d'attente, isolation, annulation, nettoyage.

- Chaque tâche dispose d'un répertoire privé (0700) sous WORK_DIR/jobs/<id>.
- L'accès à une tâche exige son identifiant ET un jeton secret remis au créateur.
- Le fichier original n'est jamais modifié : la réinjection produit une copie.
- Les répertoires sont supprimés après téléchargement explicite, annulation,
  erreur, expiration, ainsi qu'au démarrage du service (fichiers abandonnés).
- Aucun nom de fichier ni contenu n'est journalisé.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..documents.base import DocumentError
from ..documents.convert import LEGACY, conversion_warning, convert
from ..documents.detect import sniff
from ..documents.registry import get_adapter
from ..models import CheckOptions, DocLocation

LOG = logging.getLogger(__name__)

STATUSES = ("en_attente", "extraction", "analyse", "pret", "erreur", "annule")


@dataclass
class Job:
    id: str
    token_hash: str
    filename: str
    format: str
    dir: Path
    options: CheckOptions
    status: str = "en_attente"
    step: str = "En attente de traitement"
    progress: float = 0.0
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    error: str = ""
    warnings: list[dict] = field(default_factory=list)
    not_analyzed: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    engines: list[dict] = field(default_factory=list)
    degraded: bool = False
    counts: dict = field(default_factory=dict)
    exports: dict[str, dict] = field(default_factory=dict)
    task: asyncio.Task | None = None
    proc: asyncio.subprocess.Process | None = None
    cancelled: bool = False
    source_format: str = ""  # format historique converti avant analyse (doc, xls, ppt, rtf)
    reanalyse: bool = False  # nouvelle analyse demandée (extraction conservée)

    def touch(self, **kw) -> None:
        for k, v in kw.items():
            setattr(self, k, v)
        self.updated = time.time()

    def public(self) -> dict:
        adapter = get_adapter(self.format)
        return {
            "id": self.id, "filename": self.filename, "format": self.format,
            "format_label": (f"{LEGACY[self.source_format][1]}, converti en {self.format.upper()}"
                             if self.source_format else adapter.label if adapter else self.format),
            "reinjection": bool(adapter and adapter.reinjection),
            "annotations": bool(getattr(adapter, "annotations", False)),
            "limitations": list(adapter.limitations) if adapter else [],
            "status": self.status, "step": self.step, "progress": round(self.progress, 3),
            "error": self.error, "warnings": self.warnings, "not_analyzed": self.not_analyzed,
            "meta": self.meta, "engines": self.engines, "degraded": self.degraded, "counts": self.counts,
            "exports": list(self.exports.values()), "source_format": self.source_format,
            "created": self.created, "updated": self.updated,
        }


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class JobManager:
    def __init__(self, state) -> None:
        self.state = state
        self.settings = state.settings
        self.root = self.settings.work_dir / "jobs"
        self.jobs: dict[str, Job] = {}
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.workers: list[asyncio.Task] = []
        self.cleaner: asyncio.Task | None = None
        self._preview_locks: dict[str, asyncio.Lock] = {}
        self._export_locks: dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------- cycle de vie
    async def start(self) -> None:
        # Fichiers créés par l'API et le sous-processus : lisibles par leur seul propriétaire.
        os.umask(0o077)
        # Suppression des fichiers abandonnés lors d'un arrêt précédent.
        if self.root.exists():
            shutil.rmtree(self.root, ignore_errors=True)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        n = max(1, self.settings.max_concurrent_jobs)
        self.workers = [asyncio.create_task(self._worker(i)) for i in range(n)]
        self.cleaner = asyncio.create_task(self._cleanup_loop())

    async def stop(self) -> None:
        for t in self.workers + ([self.cleaner] if self.cleaner else []):
            t.cancel()
        for job in list(self.jobs.values()):
            await self._kill(job)
        shutil.rmtree(self.root, ignore_errors=True)

    def stats(self) -> dict:
        by = {s: 0 for s in STATUSES}
        for j in self.jobs.values():
            by[j.status] = by.get(j.status, 0) + 1
        return {"total": len(self.jobs), "par_statut": by, "file_attente": self.queue.qsize()}

    # ------------------------------------------------------------------- accès
    def create(self, filename: str, fmt: str, options: CheckOptions) -> tuple[Job, str]:
        jid = secrets.token_hex(16)
        token = secrets.token_urlsafe(24)
        d = self.root / jid
        d.mkdir(mode=0o700)
        job = Job(id=jid, token_hash=_hash(token), filename=filename, format=fmt, dir=d, options=options)
        self.jobs[jid] = job
        return job, token

    def get(self, jid: str, token: str) -> Job | None:
        job = self.jobs.get(jid)
        if job is None or not token or not hmac.compare_digest(job.token_hash, _hash(token)):
            return None
        return job

    def enqueue(self, job: Job) -> None:
        self.queue.put_nowait(job.id)

    def reanalyze(self, job: Job, options: CheckOptions) -> None:
        """Nouvelle analyse avec d'autres options, par la file des traitements (limite de
        concurrence, annulation, gestion des erreurs) ; l'extraction est réutilisée."""
        job.options = options
        job.reanalyse = True
        job.touch(status="en_attente", step="En attente de traitement", progress=0.0, error="")
        self.enqueue(job)

    async def cancel(self, job: Job) -> None:
        job.cancelled = True
        await self._kill(job)
        if job.status not in {"pret", "erreur"}:
            job.touch(status="annule", step="Traitement annulé", progress=0)
            # Un document annulé ne peut plus être analysé ni exporté : ses fichiers sont supprimés.
            self._purge_files(job)

    async def delete(self, job: Job) -> None:
        await self.cancel(job)
        shutil.rmtree(job.dir, ignore_errors=True)
        self.jobs.pop(job.id, None)

    async def _kill(self, job: Job) -> None:
        if job.proc and job.proc.returncode is None:
            try:
                os.killpg(job.proc.pid, 9)
            except (ProcessLookupError, PermissionError):
                pass
        if job.task and not job.task.done():
            job.task.cancel()

    # -------------------------------------------------------------- traitement
    async def run_sandbox(self, job: Job, args: list[str], timeout: int | None = None) -> None:
        mem = int(os.environ.get("SANDBOX_MEMORY_MB", "1536"))
        cpu = int(os.environ.get("SANDBOX_CPU_S", str(self.settings.job_timeout_s)))
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONPATH": os.pathsep.join(sys.path),
               "HOME": str(job.dir), "TMPDIR": str(job.dir), "PYTHONDONTWRITEBYTECODE": "1",
               # Reconnaissance de caractères : réglages et cache des pages lues (réutilisé à l'export).
               "OCR_ENABLED": "true" if self.settings.ocr_active else "false", "OCR_LANG": self.settings.ocr_lang,
               "OCR_MAX_PAGES": str(self.settings.ocr_max_pages), "OCR_DPI": str(self.settings.ocr_dpi),
               "OCR_CACHE": str(job.dir / "ocr-cache.json"),
               "OCR_PRETRAITEMENT": "true" if self.settings.ocr_preprocess else "false",
               "OCR_IMAGES": "true" if self.settings.ocr_images else "false",
               "OCR_PAGE_TIMEOUT_S": os.environ.get("OCR_PAGE_TIMEOUT_S", "180"),
               "SANDBOX_CONFINEMENT": self.settings.sandbox_confinement,
               "SANDBOX_LIMITES": f"{mem},{cpu},{self.settings.max_upload_mb * 4 + 100}"}
        if os.environ.get("TESSDATA_PREFIX"):  # modèles OCR choisis à l'installation (ocr-best)
            env["TESSDATA_PREFIX"] = os.environ["TESSDATA_PREFIX"]
        job.proc = await asyncio.create_subprocess_exec(
            sys.executable, "-I", "-m", "correcteur.documents.sandbox", *args,
            cwd=str(job.dir), env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
        try:
            _, err = await asyncio.wait_for(job.proc.communicate(), timeout or self.settings.job_timeout_s)
        except TimeoutError as exc:
            await self._kill(job)
            raise DocumentError("Délai de traitement dépassé.") from exc
        finally:
            rc = job.proc.returncode
            job.proc = None
        if job.cancelled:
            raise asyncio.CancelledError
        if rc != 0:
            msg = "Le traitement du document a échoué."
            try:
                msg = json.loads(err.decode("utf-8", "replace").strip().splitlines()[-1])["error"]
            except (ValueError, IndexError, KeyError):
                if rc == 7:
                    msg = "Confinement du traitement indisponible sur ce serveur (SANDBOX_CONFINEMENT=requis)."
                elif rc and rc < 0:
                    msg = "Le traitement a été interrompu (ressources insuffisantes ou délai dépassé)."
            raise DocumentError(msg)

    async def _worker(self, n: int) -> None:
        while True:
            jid = await self.queue.get()
            job = self.jobs.get(jid)
            if job is None or job.cancelled:
                continue
            job.task = asyncio.current_task()
            try:
                if job.reanalyse:
                    job.reanalyse = False
                    await self.analyze(job)
                else:
                    await self._process(job)
            except asyncio.CancelledError:
                if not job.cancelled:
                    raise
                job.touch(status="annule", step="Traitement annulé")
                job.task = None
                continue
            except DocumentError as exc:
                job.touch(status="erreur", step="Échec", error=str(exc))
                self._purge_files(job)
            except Exception:  # pragma: no cover
                LOG.exception("tâche %s : erreur interne", job.id)
                job.touch(status="erreur", step="Échec", error="Erreur interne lors du traitement.")
                self._purge_files(job)
            job.task = None

    def export_lock(self, job: Job) -> asyncio.Lock:
        return self._export_locks.setdefault(job.id, asyncio.Lock())

    def _purge_files(self, job: Job) -> None:
        self._preview_locks.pop(job.id, None)
        self._export_locks.pop(job.id, None)
        shutil.rmtree(job.dir, ignore_errors=True)

    async def _process(self, job: Job) -> None:
        pre: list[dict] = []
        if job.source_format:
            job.touch(status="extraction", step="Conversion du format ancien", progress=0.02)
            src = job.dir / "source"
            await convert(self.settings.converter_url, src, job.dir / "original", job.format,
                          self.settings.converter_timeout_s)
            src.unlink(missing_ok=True)
            if sniff(job.dir / "original", f"original.{job.format}") != job.format:
                raise DocumentError("La conversion du document a produit un résultat inattendu.")
            pre.append(conversion_warning(job.source_format))
        job.touch(status="extraction", step="Extraction du texte", progress=0.05)
        await self.run_sandbox(job, ["extract", job.format, "original", "extraction.json"])
        data = json.loads((job.dir / "extraction.json").read_text(encoding="utf-8"))
        job.warnings = pre + data.get("warnings", [])
        job.not_analyzed = data.get("not_analyzed", [])
        job.meta = data.get("meta", {})
        job.meta["apercu"] = self.preview_kind(job)
        await self.analyze(job, data)

    # ------------------------------------------------------------------ aperçu
    LAYOUT_FORMATS = frozenset({"docx", "pptx", "xlsx", "odt", "odp", "ods"})

    def preview_kind(self, job: Job) -> str | None:
        """« pdf » : le document est un PDF ; « rendu » : aperçu produit par LibreOffice ; None : aucun."""
        if job.format == "pdf":
            return "pdf"
        if job.format in self.LAYOUT_FORMATS and self.settings.converter_enabled:
            return "rendu"
        return None

    async def preview(self, job: Job, version: str) -> tuple[Path, dict | None]:
        """Fichier PDF d'aperçu (original ou corrigé) et, pour l'original, zones des segments.

        Le rendu est produit à la demande par le convertisseur puis conservé dans le répertoire de
        la tâche (supprimé avec elle). Les zones sont calculées dans le sous-processus confiné."""
        kind = self.preview_kind(job)
        if kind is None:
            raise DocumentError("Aucun aperçu de mise en page n’est disponible pour ce format.")
        lock = self._preview_locks.setdefault(job.id, asyncio.Lock())
        async with lock:
            if version == "corrige":
                info = job.exports.get("document")
                if not info:
                    raise DocumentError("Produisez d’abord le fichier corrigé pour en afficher l’aperçu.")
                src = job.dir / info["file"]
                if kind == "pdf":
                    return src, None
                out = job.dir / "apercu-corrige.pdf"
                if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
                    await convert(self.settings.converter_url, src, out, "pdf", self.settings.converter_timeout_s)
                return out, None
            if kind == "pdf":
                data = json.loads((job.dir / "extraction.json").read_text(encoding="utf-8"))
                zones = {s["id"]: s["boxes"] for s in data["segments"] if s.get("boxes")}
                return job.dir / "original", {"zones": zones, "found": len(zones), "total": len(data["segments"])}
            out, zfile = job.dir / "apercu-original.pdf", job.dir / "zones-original.json"
            if not out.exists():
                await convert(self.settings.converter_url, job.dir / "original", out, "pdf",
                              self.settings.converter_timeout_s)
            if not zfile.exists():
                await self.run_sandbox(job, ["zones", job.format, out.name, "extraction.json", zfile.name])
            return out, json.loads(zfile.read_text(encoding="utf-8"))

    async def analyze(self, job: Job, data: dict | None = None) -> None:
        """Analyse linguistique des segments, par lots respectant les groupes (pages, diapositives…)."""
        if data is None:
            data = json.loads((job.dir / "extraction.json").read_text(encoding="utf-8"))
        segments = data["segments"]
        job.touch(status="analyse", step="Analyse linguistique", progress=0.1)
        orch = self.state.orchestrator
        terms = self.state.instance_terms(job.options.profile)
        results: dict[str, list[dict]] = {}
        batch: list[dict] = []
        batch_len = 0
        limit = self.settings.chunk_chars
        done = 0
        engines: dict[str, dict] = {}
        degraded = False

        async def flush() -> None:
            nonlocal batch, batch_len, degraded
            if not batch:
                return
            # Les sauts de ligne internes sont remplacés par une espace (même longueur : positions intactes).
            texts = [s["text"].replace("\r", " ").replace("\n", " ").replace("\x0b", " ") for s in batch]
            # Double saut de ligne : séparateur de paragraphes pour les deux moteurs (LanguageTool
            # rattache sinon deux segments consécutifs à la même phrase).
            joined = "\n\n".join(texts)
            res = await orch.check(joined, job.options, terms)
            degraded = degraded or res.degraded
            for e in res.engines:
                prev = engines.get(e.name)
                if prev is None or e.status != "ok":
                    engines[e.name] = e.model_dump()
            offsets = []
            pos = 0
            for t in texts:
                offsets.append(pos)
                pos += len(t) + 2
            for sug in res.suggestions:
                # Segment contenant la suggestion (une suggestion à cheval sur deux segments est ignorée).
                idx = max(i for i, o in enumerate(offsets) if o <= sug.start)
                seg = batch[idx]
                a, b = sug.start - offsets[idx], sug.end - offsets[idx]
                if b > len(texts[idx]):
                    continue
                if any(p0 < b and a < p1 for p0, p1 in seg.get("meta", {}).get("protected", [])):
                    continue
                d = sug.model_dump()
                d["start"], d["end"] = a, b
                d["start_utf16"] = len(seg["text"][:a].encode("utf-16-le")) // 2
                d["end_utf16"] = len(seg["text"][:b].encode("utf-16-le")) // 2
                d["location"] = DocLocation(segment_id=seg["id"], label=seg["label"], page=seg.get("page")).model_dump()
                d["conflicts"] = [c for c in d["conflicts"]]
                results.setdefault(seg["id"], []).append(d)
            batch, batch_len = [], 0

        current_group = None
        for s in segments:
            if job.cancelled:
                raise asyncio.CancelledError
            if not s.get("editable", True) and not s["text"].strip():
                continue
            if batch and (batch_len + len(s["text"]) > limit or s["group"] != current_group):
                await flush()
            current_group = s["group"]
            batch.append(s)
            batch_len += len(s["text"]) + 1
            done += 1
            job.touch(progress=0.1 + 0.85 * done / max(1, len(segments)))
        await flush()

        counts: dict[str, int] = {}
        for lst in results.values():
            for d in lst:
                counts[d["category"]] = counts.get(d["category"], 0) + 1
        (job.dir / "results.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
        job.touch(status="pret", step="Analyse terminée", progress=1.0, engines=list(engines.values()),
                  degraded=degraded, counts=counts)

    # ---------------------------------------------------------------- nettoyage
    async def _cleanup_loop(self) -> None:
        while True:
            await asyncio.sleep(60)
            await self.sweep()

    async def sweep(self, now: float | None = None) -> None:
        """Supprime les tâches inactives depuis plus de JOB_RETENTION_MINUTES et les répertoires orphelins."""
        limit = (now or time.time()) - self.settings.job_retention_minutes * 60
        for job in list(self.jobs.values()):
            if job.updated < limit:
                LOG.info("tâche %s expirée : suppression", job.id)
                await self.delete(job)
        for d in self.root.iterdir() if self.root.exists() else []:
            if d.name not in self.jobs:
                shutil.rmtree(d, ignore_errors=True)
