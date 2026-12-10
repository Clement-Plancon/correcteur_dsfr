# Correcteur — free, offline French proofreading

[Version française](README.md)

A web application for French spelling, grammar, typography and style checking,
built for public administrations and organisations that cannot send their texts
to an online service.

- **Free software**: EUPL-1.2; LanguageTool (LGPL) and Grammalecte (GPL, separate
  container) engines.
- **Sovereign and offline**: no remote resource, no telemetry, no API key; can be
  installed on an air-gapped server.
- **Confidential**: texts are checked in memory and never logged or stored.
  Uploaded documents are deleted automatically.
- **French government design system (DSFR)** interface, with a neutral theme for
  organisations outside the French State.

> Status: version 1.0.0 in preparation (not released). See [ROADMAP.md](ROADMAP.md)
> and [known limitations](docs/LIMITATIONS.md) (in French).

## Features

- Editor with category underlines, keyboard navigation, explanations, single or
  bulk fixes, before/after comparison, statistics.
- Three sources run in parallel — LanguageTool, Grammalecte and the project's own
  deterministic engine (no AI); results are **merged** with provenance and a degraded mode
  when an engine is unavailable.
- **No generative AI**: an experimental local language-model review exists (image shipped
  without a model), disabled by default.
- Document correction **preserving formatting**: only corrected text nodes
  are rewritten (edge cases are reported, see `docs/FORMAT_SUPPORT.md`); the original file is never modified. Formats: TXT, Markdown,
  CSV, DOCX, PPTX, XLSX, ODT, ODP, ODS, HTML, EPUB, EML e-mails, PDF (annotated copy, or direct correction where reliable), images and scanned PDFs through local OCR; DOC, XLS, PPT and RTF through an optional
  LibreOffice conversion service (output in the modern format) — see
  [docs/FORMAT_SUPPORT.md](docs/FORMAT_SUPPORT.md) for exact support and limits.
- Personal (browser) and instance dictionaries; conjugation, synonyms,
  readability tools; administration page.

## Measured quality

Scores come from an annotated corpus with a strict development/test split and are
published as measured: [docs/BENCHMARKS.md](docs/BENCHMARKS.md), raw results in
`evaluation/results/*.json`. The corpus is still small.

## Quick start

Step-by-step guide (in French) for a first deployment with the offline package, Portainer or
the sources: [docs/INSTALLATION_RAPIDE.md](docs/INSTALLATION_RAPIDE.md).

Requires Docker Engine 24+ with Compose v2 (Debian 13 recommended).

```bash
cp deploy/.env.example deploy/.env
```

```bash
scripts/init-secrets.sh
```

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

The UI listens on `http://127.0.0.1:8080`; put your HTTPS reverse proxy in front.
Air-gapped installation, updates and backups: [docs/AIRGAP.md](docs/AIRGAP.md).
Portainer: deploy `deploy/portainer/correcteur-stack.yml` as a stack and set
`ADMIN_TOKEN_PATH` (absolute path of the admin token file on the Docker host; see the
Portainer section of docs/AIRGAP.md).

## Licence

Project code: [EUPL-1.2](LICENSE). Third-party components: [NOTICE](NOTICE) and
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). The Grammalecte service is
GPL-3.0-or-later and runs in its own container, reached over HTTP only.
