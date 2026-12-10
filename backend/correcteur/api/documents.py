"""Routes de correction de documents."""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, ValidationError

from ..documents.base import DocumentError, Edit, apply_edits_to_string
from ..documents.convert import LEGACY
from ..documents.detect import sniff
from ..documents.registry import IMAGE_IDS, get_adapter
from ..jobs.manager import Job
from ..models import CheckOptions
from .deps import AppState, get_state

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

_UNSUPPORTED = {
    "ole-chiffre": "Les documents chiffrés ou protégés par mot de passe ne sont pas pris en charge.",
    "ole-inconnu": "Ce document Office ancien n’est pas d’un type reconnu (Word, Excel ou PowerPoint).",
    "docm": "Les documents Word contenant des macros (DOCM) sont refusés par sécurité.",
    "pptm": "Les présentations contenant des macros (PPTM) sont refusées par sécurité.",
    "xlsm": "Les classeurs contenant des macros (XLSM) sont refusés par sécurité.",
    "binaire": "Ce fichier n’est pas reconnu comme un document pris en charge.",
    "zip": "Les archives ZIP ne sont pas acceptées.",
}


def safe_name(name: str) -> str:
    name = unicodedata.normalize("NFC", Path(name or "document").name)
    name = re.sub(r"[\x00-\x1f<>:\"/\\|?*]", "_", name).strip(" .") or "document"
    return name[:150]


def job_or_404(state: AppState, jid: str, token: str | None) -> Job:
    job = state.jobs.get(jid, token or "")
    if job is None:
        raise HTTPException(404, "Document introuvable ou expiré.")
    return job


@router.post("", status_code=201, summary="Déposer un ou plusieurs documents")
async def upload(files: list[UploadFile] = File(...), options: str = Form("{}"),  # noqa: B008
                 state: AppState = Depends(get_state)) -> list[dict]:  # noqa: B008
    try:
        opts = CheckOptions(**json.loads(options or "{}"))
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, "Options d’analyse invalides.") from exc
    if len(files) > 20:
        raise HTTPException(413, "20 fichiers au maximum par envoi.")
    limit = state.settings.max_upload_mb * 1024 * 1024
    out = []
    for f in files:
        name = safe_name(f.filename or "document")
        job, token = state.jobs.create(name, "inconnu", opts)
        dest = job.dir / "original"
        size = 0
        try:
            with dest.open("wb") as w:
                while chunk := await f.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        raise DocumentError(f"Fichier trop volumineux (maximum {state.settings.max_upload_mb} Mo).")
                    w.write(chunk)
            fmt = sniff(dest, name)
            if fmt in _UNSUPPORTED:
                raise DocumentError(_UNSUPPORTED[fmt])
            if fmt in LEGACY:
                if not state.settings.converter_enabled:
                    raise DocumentError(f"Les documents {LEGACY[fmt][1]} nécessitent le service de conversion, "
                                        "qui n’est pas activé sur cette instance.")
                dest.rename(job.dir / "source")
                job.source_format, fmt = fmt, LEGACY[fmt][0]
            if fmt in IMAGE_IDS and not state.settings.ocr_active:
                raise DocumentError("Les images nécessitent la reconnaissance de caractères, qui n’est pas "
                                    "activée sur cette instance.")
            if get_adapter(fmt) is None:
                raise DocumentError(f"Le format « {fmt.upper()} » n’est pas encore pris en charge "
                                    "(voir la page d’aide sur les formats).")
            job.format = fmt
            state.jobs.enqueue(job)
            out.append({**job.public(), "token": token})
        except DocumentError as exc:
            await state.jobs.delete(job)
            out.append({"id": None, "filename": name, "status": "erreur", "error": str(exc)})
    return out


@router.get("/{jid}", summary="État d’un document")
async def status(jid: str, x_document_token: str | None = Header(None),
                 state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    return job_or_404(state, jid, x_document_token).public()


@router.get("/{jid}/result", summary="Segments et suggestions")
async def result(jid: str, x_document_token: str | None = Header(None),
                 state: AppState = Depends(get_state)) -> Response:  # noqa: B008
    job = job_or_404(state, jid, x_document_token)
    if job.status != "pret":
        raise HTTPException(409, "L’analyse n’est pas terminée.")
    ext = json.loads((job.dir / "extraction.json").read_text(encoding="utf-8"))
    res = (job.dir / "results.json").read_text(encoding="utf-8")
    body = '{"job":' + json.dumps(job.public(), ensure_ascii=False) + ',"segments":' + \
        json.dumps(ext["segments"], ensure_ascii=False) + ',"suggestions":' + res + "}"
    return Response(body, media_type="application/json")


@router.post("/{jid}/cancel", summary="Annuler le traitement")
async def cancel(jid: str, x_document_token: str | None = Header(None),
                 state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    job = job_or_404(state, jid, x_document_token)
    await state.jobs.cancel(job)
    return job.public()


@router.delete("/{jid}", status_code=204, summary="Supprimer immédiatement le document et ses fichiers")
async def delete(jid: str, x_document_token: str | None = Header(None),
                 state: AppState = Depends(get_state)) -> Response:  # noqa: B008
    job = job_or_404(state, jid, x_document_token)
    await state.jobs.delete(job)
    return Response(status_code=204)


class Reanalyze(BaseModel):
    options: CheckOptions


@router.post("/{jid}/analyze", summary="Relancer l’analyse avec d’autres options")
async def reanalyze(jid: str, body: Reanalyze, x_document_token: str | None = Header(None),
                    state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    job = job_or_404(state, jid, x_document_token)
    if job.status not in {"pret"}:
        raise HTTPException(409, "Le document doit être analysé avant de relancer l’analyse.")
    state.jobs.reanalyze(job, body.options)
    return job.public()


class Decision(BaseModel):
    segment_id: str = Field(max_length=100)
    suggestion_id: str = Field(default="", max_length=64)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    replacement: str = Field(max_length=2000)


class ExportRequest(BaseModel):
    kind: str = Field(pattern="^(document|texte|rapport-csv|rapport-json)$")
    decisions: list[Decision] = Field(default_factory=list, max_length=200_000)
    # PDF : « annotation » (copie annotée, texte inchangé) ou « directe » (texte remplacé lorsque c'est fiable).
    mode_pdf: str = Field("annotation", pattern="^(annotation|directe)$")
    # Word : « directe » (texte remplacé) ou « suivi » (modifications suivies à accepter ou refuser).
    mode_docx: str = Field("directe", pattern="^(directe|suivi)$")


def _group(decisions: list[Decision]) -> dict[str, list[Edit]]:
    out: dict[str, list[Edit]] = {}
    for d in decisions:
        out.setdefault(d.segment_id, []).append(Edit(d.start, d.end, d.replacement, d.suggestion_id))
    return out


def _mode_export(fmt: str, body: ExportRequest) -> str:
    if fmt == "pdf":
        return body.mode_pdf
    if fmt == "docx" and body.mode_docx == "suivi":
        return "suivi"
    return ""


def _stem(name: str) -> str:
    return Path(name).stem or "document"


@router.post("/{jid}/export", summary="Produire un fichier corrigé, le texte corrigé ou un rapport")
async def export(jid: str, body: ExportRequest, x_document_token: str | None = Header(None),
                 state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    job = job_or_404(state, jid, x_document_token)
    # Un export à la fois par document : fichiers de travail (edits.json, export.bin) et
    # sous-processus partagés (un double clic produirait sinon un mélange des décisions).
    async with state.jobs.export_lock(job):
        return await _export(state, job, body)


async def _export(state: AppState, job, body: ExportRequest) -> dict:
    if job.status != "pret":
        raise HTTPException(409, "L’analyse n’est pas terminée.")
    edits = _group(body.decisions)
    ext = json.loads((job.dir / "extraction.json").read_text(encoding="utf-8"))
    segments = {s["id"]: s for s in ext["segments"]}
    stem = _stem(job.filename)
    report: dict = {"applied": [], "skipped": [], "warnings": []}
    if body.kind == "document":
        adapter = get_adapter(job.format)
        if adapter is None or not adapter.reinjection:
            raise HTTPException(400, "Ce format ne permet pas encore la réinjection des corrections ; "
                                     "téléchargez le texte corrigé ou le rapport.")
        suffix = f".{job.format}" if job.source_format else (Path(job.filename).suffix or f".{job.format}")
        annotated = getattr(adapter, "annotations", False) and body.mode_pdf != "directe"
        suivi = job.format == "docx" and body.mode_docx == "suivi"
        out_name = (f"{stem} (annoté){suffix}" if annotated else
                    f"{stem} (modifications suivies){suffix}" if suivi else f"{stem} (corrigé){suffix}")
        (job.dir / "edits.json").write_text(json.dumps(
            {k: [e.__dict__ for e in v] for k, v in edits.items()}, ensure_ascii=False), encoding="utf-8")
        try:
            await state.jobs.run_sandbox(job, ["apply", job.format, "original", "extraction.json", "edits.json",
                                               "export.bin", "export-report.json",
                                               _mode_export(job.format, body)])
        except DocumentError as exc:
            raise HTTPException(422, str(exc)) from exc
        report = json.loads((job.dir / "export-report.json").read_text(encoding="utf-8"))
        mime = report.get("output_mime") or "application/octet-stream"
        target = "export.bin"
    elif body.kind == "texte":
        parts = []
        for sid, seg in segments.items():
            txt, applied, skipped = apply_edits_to_string(seg["text"], edits.get(sid, []))
            report["applied"] += applied
            report["skipped"] += skipped
            parts.append(txt)
        (job.dir / "export.txt").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
        out_name, mime, target = f"{stem} (texte corrigé).txt", "text/plain; charset=utf-8", "export.txt"
    else:
        results = json.loads((job.dir / "results.json").read_text(encoding="utf-8"))
        accepted = {d.suggestion_id: d.replacement for d in body.decisions}
        rows = []
        for sid, lst in results.items():
            for s in lst:
                rows.append({
                    "emplacement": s["location"]["label"] if s.get("location") else "",
                    "categorie": s["category"], "sous_categorie": s["subcategory"], "nature": s["kind"],
                    "texte": s["original"], "suggestions": " | ".join(s["replacements"]),
                    "message": s["message"], "moteurs": ", ".join(x["engine"] for x in s["sources"]),
                    "regle": s["rule_id"],
                    "decision": "appliquée" if s["id"] in accepted else "non appliquée",
                    "correction_retenue": accepted.get(s["id"], ""),
                })
        if body.kind == "rapport-csv":
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else ["emplacement"], delimiter=";")
            w.writeheader()
            w.writerows(rows)
            (job.dir / "rapport.csv").write_text("﻿" + buf.getvalue(), encoding="utf-8")
            out_name, mime, target = f"{stem} (rapport).csv", "text/csv; charset=utf-8", "rapport.csv"
        else:
            payload = {"document": job.filename, "format": job.format, "moteurs": job.engines,
                       "avertissements": job.warnings, "non_analyse": job.not_analyzed, "suggestions": rows}
            (job.dir / "rapport.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
            out_name, mime, target = f"{stem} (rapport).json", "application/json", "rapport.json"
    info = {"kind": body.kind, "name": out_name, "mime": mime, "file": target,
            "applied": len(report.get("applied", [])), "skipped": report.get("skipped", []),
            "warnings": report.get("warnings", [])}
    job.exports[body.kind] = info
    job.touch()
    return info


@router.get("/{jid}/download/{kind}", summary="Télécharger un export")
async def download(jid: str, kind: str, token: str | None = None,
                   x_document_token: str | None = Header(None),
                   state: AppState = Depends(get_state)) -> FileResponse:  # noqa: B008
    job = job_or_404(state, jid, x_document_token or token)
    info = job.exports.get(kind)
    if not info:
        raise HTTPException(404, "Aucun export de ce type.")
    return FileResponse(job.dir / info["file"], media_type=info["mime"], filename=info["name"],
                        headers={"Cache-Control": "no-store"})


@router.get("/{jid}/original", summary="Fichier original (aperçu)")
async def original(jid: str, token: str | None = None, x_document_token: str | None = Header(None),
                   state: AppState = Depends(get_state)) -> FileResponse:  # noqa: B008
    job = job_or_404(state, jid, x_document_token or token)
    return FileResponse(job.dir / "original", media_type="application/octet-stream", filename=job.filename,
                        headers={"Cache-Control": "no-store", "Content-Security-Policy": "sandbox"})


@router.get("/{jid}/apercu/zones", summary="Aperçu de mise en page : zones des segments")
async def preview_zones(jid: str, x_document_token: str | None = Header(None),
                        state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    """Produit si besoin le rendu PDF de l'original (LibreOffice) et renvoie l'emplacement de chaque
    segment : ``{zones: {segment: [[début, fin, page, x0, y0, x1, y1], …]}, found, total}``
    (positions UTF-16, page à partir de 0, rectangle en points, origine en bas à gauche)."""
    job = job_or_404(state, jid, x_document_token)
    if job.status != "pret":
        raise HTTPException(409, "L’analyse n’est pas terminée.")
    try:
        _, zones = await state.jobs.preview(job, "original")
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc
    return zones or {"zones": {}, "found": 0, "total": 0}


@router.get("/{jid}/apercu.pdf", summary="Aperçu de mise en page (PDF de l’original ou du fichier corrigé)")
async def preview_pdf(jid: str, version: str = "original", token: str | None = None,
                      x_document_token: str | None = Header(None),
                      state: AppState = Depends(get_state)) -> FileResponse:  # noqa: B008
    job = job_or_404(state, jid, x_document_token or token)
    if version not in {"original", "corrige"}:
        raise HTTPException(400, "Version inconnue.")
    if job.status != "pret":
        raise HTTPException(409, "L’analyse n’est pas terminée.")
    try:
        path, _ = await state.jobs.preview(job, version)
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc
    return FileResponse(path, media_type="application/pdf",
                        headers={"Cache-Control": "no-store", "Content-Security-Policy": "sandbox",
                                 "X-Content-Type-Options": "nosniff"})
