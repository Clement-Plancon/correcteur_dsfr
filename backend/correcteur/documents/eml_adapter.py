"""Adaptateur courriel (EML, RFC 5322 / MIME).

Le message est découpé en parties MIME **sur ses octets** (frontières ``--boundary``), sans
re-sérialisation : seule la partie corrigée est décodée, modifiée puis ré-encodée avec son propre
codage de transfert (quoted-printable, base64, 7 ou 8 bits) ; en-têtes, autres parties, pièces
jointes et frontières restent identiques octet pour octet.

Analysés : l'objet (en-tête ``Subject``, mots encodés RFC 2047), le corps texte et le corps HTML
(texte visible, voir ``html_adapter``). Pour un message ``multipart/alternative`` qui contient les
deux versions, la version HTML est analysée et chaque correction est reportée dans la version
texte lorsque le paragraphe y figure à l'identique (aux retours à la ligne près).

Jamais analysés : texte cité (lignes commençant par « > »), pièces jointes, messages transférés en
pièce jointe, autres en-têtes. Refusés : messages chiffrés (S/MIME, OpenPGP).
"""

from __future__ import annotations

import base64
import email
import email.policy
import quopri
import re
from dataclasses import dataclass, field
from email.header import Header, decode_header, make_header
from pathlib import Path

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_, plan_edits
from .html_adapter import parse, rewrite

MAX_RAW = 25 * 1024 * 1024
MAX_DEPTH = 20


@dataclass
class Part:
    path: str  # « 1.2 » : position dans l'arborescence MIME
    start: int  # début des en-têtes
    body_start: int
    end: int  # fin du corps
    ctype: str
    params: dict[str, str]
    cte: str
    disposition: str
    children: list[Part] = field(default_factory=list)


def _headers(raw: bytes, start: int, end: int) -> tuple[email.message.Message, int]:
    """En-têtes d'une partie et position du début de son corps."""
    m = re.compile(rb"\r?\n\r?\n").search(raw, start, end)
    if raw[start:start + 2] in (b"\r\n",) or raw[start:start + 1] == b"\n":  # pas d'en-tête
        head_end = start
        body = start + (2 if raw[start:start + 2] == b"\r\n" else 1)
    elif m is None:
        head_end, body = end, end
    else:
        head_end, body = m.start(), m.end()
    msg = email.message_from_bytes(raw[start:head_end] + b"\n\n", policy=email.policy.compat32)
    return msg, body


def _part(raw: bytes, start: int, end: int, path: str, depth: int = 0) -> Part:
    if depth > MAX_DEPTH:
        raise DocumentError("Structure du message trop profonde.")
    msg, body = _headers(raw, start, end)
    ctype = msg.get_content_type()
    params = {k.lower(): v for k, v in (msg.get_params() or [])[1:]}
    cte = (msg.get("Content-Transfer-Encoding") or "7bit").strip().lower()
    disp = (msg.get("Content-Disposition") or "").split(";")[0].strip().lower()
    part = Part(path, start, body, end, ctype, params, cte, disp)
    if ctype.startswith("multipart/") and params.get("boundary"):
        b = re.escape(params["boundary"].encode("utf-8", "replace"))
        delim = re.compile(rb"(?:^|(?<=\n))--" + b + rb"(--)?[ \t]*(?:\r?\n|$)")
        marks = list(delim.finditer(raw, body, end))
        for i, mk in enumerate(marks):
            if mk.group(1):  # délimiteur final
                break
            nxt = marks[i + 1].start() if i + 1 < len(marks) else end
            # Le saut de ligne qui précède un délimiteur lui appartient.
            stop = nxt
            if raw[stop - 2:stop] == b"\r\n":
                stop -= 2
            elif raw[stop - 1:stop] == b"\n":
                stop -= 1
            part.children.append(_part(raw, mk.end(), max(mk.end(), stop), f"{path}.{i + 1}" if path else str(i + 1),
                                       depth + 1))
    return part


def _walk(p: Part):
    yield p
    for c in p.children:
        yield from _walk(c)


def decode_body(raw: bytes, p: Part) -> str | None:
    """Texte d'une partie, ou None si son codage n'est pas lisible."""
    data = raw[p.body_start:p.end]
    try:
        if p.cte == "base64":
            data = base64.b64decode(re.sub(rb"\s+", b"", data), validate=False)
        elif p.cte == "quoted-printable":
            data = quopri.decodestring(data)
        text = data.decode(p.params.get("charset", "us-ascii"))
    except (LookupError, UnicodeDecodeError, ValueError):
        return None
    # Fins de ligne normalisées ; le codage d'origine est rétabli par ``encode_body``.
    return text.replace("\r\n", "\n")


def decoded_crlf(raw: bytes, p: Part) -> bool:
    """Le contenu décodé (base64) utilise des fins de ligne CRLF."""
    if p.cte != "base64":
        return False
    try:
        return b"\r\n" in base64.b64decode(re.sub(rb"\s+", b"", raw[p.body_start:p.end]))
    except ValueError:
        return False


def _nl(raw: bytes) -> bytes:
    return b"\r\n" if b"\r\n" in raw[:4096] else b"\n"


def encode_body(text: str, p: Part, nl: bytes, crlf: bool = False) -> tuple[bytes, str, str]:
    """Corps ré-encodé avec le codage de la partie ; (octets, codage de transfert, jeu de caractères)."""
    charset = p.params.get("charset", "us-ascii")
    try:
        data = text.encode(charset)
    except (UnicodeEncodeError, LookupError):
        charset = "utf-8"
        data = text.encode("utf-8")
    cte = p.cte
    if cte in ("7bit", "") and any(b > 127 for b in data):
        cte = "quoted-printable"
    if cte == "base64":
        if crlf:
            data = data.replace(b"\n", b"\r\n")
        b64 = base64.b64encode(data)
        out = nl.join(b64[i:i + 76] for i in range(0, len(b64), 76))
    elif cte == "quoted-printable":
        out = quopri.encodestring(data)
        if nl == b"\r\n":
            out = out.replace(b"\n", b"\r\n")
    else:
        out = data.replace(b"\n", nl) if nl == b"\r\n" else data
    # Fin de partie : le dernier saut de ligne éventuel du corps d'origine est conservé tel quel.
    return out, cte, charset


def paragraphs(text: str) -> list[tuple[int, int]]:
    """Paragraphes d'un corps texte (séparés par des lignes vides), hors texte cité."""
    out = []
    for m in re.finditer(r"(?:[^\n]*\S[^\n]*(?:\n|$))+", text):
        a, b = m.start(), m.end()
        block = text[a:b].rstrip("\n")
        lines = block.split("\n")
        if any(ln.lstrip().startswith(">") for ln in lines):
            continue  # texte cité d'un message précédent
        if block.strip() in ("--", "-- "):
            continue
        out.append((a, a + len(block)))
    return out


@dataclass
class Body:
    part: Part
    kind: str  # plain | html
    text: str


class EmlAdapter(Adapter):
    format_id = "eml"
    label = "Courriel (EML)"
    extensions = (".eml",)
    mime = "message/rfc822"
    reinjection = True
    limitations = (
        "Objet, corps texte et corps HTML analysés ; pièces jointes, texte cité et autres en-têtes non analysés.",
        "Seule la partie corrigée du message est ré-encodée ; le reste est recopié octet pour octet.",
        "Les messages chiffrés sont refusés ; la signature d’un message signé n’est plus valide après correction.",
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _load(self, path: Path) -> tuple[bytes, Part, email.message.Message]:
        if path.stat().st_size > MAX_RAW:
            raise DocumentError("Message trop volumineux.")
        raw = path.read_bytes()
        root = _part(raw, 0, len(raw), "")
        for p in _walk(root):
            if p.ctype == "multipart/encrypted" or (
                    p.ctype in ("application/pkcs7-mime", "application/x-pkcs7-mime")
                    and "signed" not in p.params.get("smime-type", "")):
                raise DocumentError("Les messages chiffrés ne sont pas pris en charge.")
        msg, _ = _headers(raw, 0, len(raw))
        return raw, root, msg

    @staticmethod
    def _bodies(raw: bytes, root: Part) -> tuple[list[Body], list[Body], list[str]]:
        """Corps analysés, corps texte doublés par une version HTML (corrections reportées), notes."""
        analyzed: list[Body] = []
        twins: list[Body] = []
        notes: list[str] = []
        attachments = 0

        def visit(p: Part, in_alt_with_html: bool) -> None:
            nonlocal attachments
            if p.children:
                alt_html = p.ctype == "multipart/alternative" and any(c.ctype == "text/html" for c in p.children)
                for c in p.children:
                    visit(c, alt_html)
                return
            if p.disposition == "attachment" or p.ctype not in ("text/plain", "text/html"):
                if p.ctype == "message/rfc822":
                    notes.append("message transféré en pièce jointe")
                elif p.ctype not in ("application/pkcs7-signature", "application/pgp-signature",
                                     "application/x-pkcs7-signature"):
                    attachments += 1
                return
            text = decode_body(raw, p)
            if text is None:
                notes.append("partie de texte dans un codage non reconnu")
                return
            body = Body(p, "html" if p.ctype == "text/html" else "plain", text)
            (twins if body.kind == "plain" and in_alt_with_html else analyzed).append(body)

        visit(root, False)
        if attachments:
            notes.append(f"pièces jointes ({attachments}) : à déposer séparément pour les analyser")
        return analyzed, twins, notes

    def extract(self, path: Path) -> Extraction:
        raw, root, msg = self._load(path)
        segs: list[Segment] = []
        subject = msg.get("Subject")
        if subject:
            text = str(make_header(decode_header(subject))).replace("\r", "").replace("\n", "")
            text = re.sub(r"\s+", " ", text).strip()
            if text:
                segs.append(Segment(id="objet", text=text, label="Objet", group="entete", group_label="En-tête",
                                    kind="titre", meta={"subject": True}))
        analyzed, twins, notes = self._bodies(raw, root)
        for body in analyzed:
            where = "version HTML" if body.kind == "html" else "texte"
            group, glabel = f"corps-{body.part.path or 0}", f"Corps du message ({where})"
            if body.kind == "html":
                blocks, _ = parse(body.text)
                for i, b in enumerate(blocks):
                    if b.tag == "title" or not b.text.strip():
                        continue
                    segs.append(Segment(id=f"{body.part.path}#b{i}", text=b.text, label=f"Corps, {b.label}",
                                        group=group, group_label=glabel,
                                        meta={"part": body.part.path, "index": i, "html": True}))
            else:
                for k, (a, b) in enumerate(paragraphs(body.text), start=1):
                    segs.append(Segment(id=f"{body.part.path}#p{a}", text=body.text[a:b],
                                        label=f"Corps, paragraphe {k}", group=group, group_label=glabel,
                                        meta={"part": body.part.path, "start": a}))
        warnings: list[Warning_] = []
        if twins:
            warnings.append(Warning_("eml-alternative", "Le message contient une version HTML et une version texte : "
                                     "la version HTML est analysée, les corrections sont reportées dans la version "
                                     "texte lorsque le paragraphe y figure à l’identique.", "information"))
        if any(p.ctype == "multipart/signed" for p in _walk(root)) or msg.get("DKIM-Signature"):
            warnings.append(Warning_("signature", "Le message est signé : la signature ne sera plus valide après "
                                     "correction.", "avertissement"))
        not_analyzed = ["texte cité des messages précédents (lignes « > »)",
                        "expéditeur, destinataires et autres en-têtes", *notes]
        return Extraction(segments=segs, warnings=warnings, not_analyzed=not_analyzed,
                          meta={"parties": sum(1 for _ in _walk(root))})

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        raw, root, msg = self._load(path)
        nl = _nl(raw)
        rep = ApplyReport(output_mime=self.mime)
        analyzed, twins, _ = self._bodies(raw, root)
        by_path = {b.part.path: b for b in analyzed}
        replacements: list[tuple[int, int, bytes]] = []  # (début, fin, octets) dans le message
        new_texts: dict[str, str] = {}
        twin_edits: list[tuple[str, list[Edit]]] = []  # (texte du bloc HTML, corrections retenues)

        for sid, lst in edits.items():
            seg = segments.get(sid)
            if seg is None:
                rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable"} for e in lst]
                continue
            if sid == "objet":
                self._subject(raw, msg, seg, lst, nl, rep, replacements)
                continue
        # Corps : corrections regroupées par partie.
        per_part: dict[str, dict[str, list[Edit]]] = {}
        for sid, lst in edits.items():
            seg = segments.get(sid)
            if sid == "objet" or seg is None:
                continue
            per_part.setdefault(seg["meta"].get("part", ""), {})[sid] = lst
        for ppath, part_edits in per_part.items():
            body = by_path.get(ppath)
            if body is None:
                rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "partie du message introuvable"}
                                for lst in part_edits.values() for e in lst]
                continue
            if body.kind == "html":
                sub = ApplyReport()
                new = rewrite(body.text, part_edits, segments, sub)
                rep.applied += sub.applied
                rep.skipped += sub.skipped
                rep.warnings += sub.warnings
                if sub.applied:
                    new_texts[ppath] = new
                    applied = set(sub.applied)
                    for sid, lst in part_edits.items():
                        kept = [e for e in lst if e.suggestion_id in applied]
                        if kept:
                            twin_edits.append((segments[sid]["text"], kept))
            else:
                text = body.text
                flat: list[tuple[Edit, str]] = []
                for sid, lst in part_edits.items():
                    a = segments[sid]["meta"].get("start", -1)
                    seg_text = segments[sid]["text"]
                    if a < 0 or text[a:a + len(seg_text)] != seg_text:
                        rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable ou "
                                         "modifié"} for e in lst]
                        continue
                    kept, bad = plan_edits(lst, len(seg_text))
                    rep.skipped += bad
                    flat += [(Edit(a + e.start, a + e.end, e.replacement, e.suggestion_id), sid) for e in kept]
                if flat:
                    for e, _ in sorted(flat, key=lambda t: (t[0].start, t[0].end), reverse=True):
                        text = text[:e.start] + e.replacement + text[e.end:]
                        rep.applied.append(e.suggestion_id)
                    new_texts[ppath] = text
        # Version texte doublant la version HTML : report des corrections sur les paragraphes identiques.
        missed = 0
        for twin in twins:
            text = twin.text
            spans = paragraphs(text)
            done: list[tuple[int, Edit]] = []
            for block_text, kept in twin_edits:
                hit = next((a for a, b in spans if text[a:b].replace("\n", " ") == block_text),
                           None)
                if hit is None:
                    missed += 1
                    continue
                done += [(hit, e) for e in kept]
            if done:
                for a, e in sorted(done, key=lambda t: (t[0] + t[1].start, t[0] + t[1].end), reverse=True):
                    text = text[:a + e.start] + e.replacement + text[a + e.end:]
                new_texts[twin.part.path] = text
        if twins and missed:
            rep.warnings.append(Warning_("eml-alternative", f"{missed} paragraphe(s) corrigé(s) dans la version HTML "
                                         "n’ont pas été retrouvés dans la version texte du message, qui garde "
                                         "l’ancien texte à ces endroits.", "avertissement"))
        parts = {p.path: p for p in _walk(root)}
        for ppath, text in new_texts.items():
            p = parts[ppath]
            tail = raw[p.body_start:p.end]
            end_nl = tail[len(tail.rstrip(b"\r\n")):]  # saut de ligne final du corps d'origine
            data, cte, charset = encode_body(text.rstrip("\n") if end_nl else text, p, nl, decoded_crlf(raw, p))
            data = data.rstrip(b"\r\n") + end_nl if end_nl else data
            replacements.append((p.body_start, p.end, data))
            head = raw[p.start:p.body_start]
            new_head = self._part_headers(head, p, cte, charset, nl)
            if new_head != head:
                replacements.append((p.start, p.body_start, new_head))
        out_raw = raw
        for a, b, data in sorted(replacements, key=lambda t: t[0], reverse=True):
            out_raw = out_raw[:a] + data + out_raw[b:]
        out.write_bytes(out_raw)
        rep.output_name = path.name
        return rep

    @staticmethod
    def _part_headers(head: bytes, p: Part, cte: str, charset: str, nl: bytes) -> bytes:
        """En-têtes de la partie mis à jour si le codage ou le jeu de caractères a dû changer."""
        if cte != p.cte:
            pat = re.compile(rb"(?im)^Content-Transfer-Encoding:[^\r\n]*(\r?\n[ \t][^\r\n]*)*")
            line = b"Content-Transfer-Encoding: " + cte.encode()
            head = pat.sub(line, head, count=1) if pat.search(head) else (
                head.rstrip(b"\r\n") + nl + line + head[len(head.rstrip(b"\r\n")):])
        if charset != p.params.get("charset", "us-ascii"):
            pat = re.compile(rb'(?i)(charset=)("?)[^";\s]*("?)')
            if pat.search(head):
                head = pat.sub(lambda m: m.group(1) + m.group(2) + charset.encode() + m.group(3), head, count=1)
            else:
                ct = re.compile(rb"(?im)^(Content-Type:[^\r\n]*)")
                head = ct.sub(lambda m: m.group(1) + b"; charset=" + charset.encode(), head, count=1)
        return head

    @staticmethod
    def _subject(raw: bytes, msg, seg: dict, lst: list[Edit], nl: bytes, rep: ApplyReport,
                 replacements: list) -> None:
        current = str(make_header(decode_header(msg.get("Subject", "")))).replace("\r", "").replace("\n", "")
        current = re.sub(r"\s+", " ", current).strip()
        if current != seg["text"]:
            rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "objet modifié"} for e in lst]
            return
        kept, bad = plan_edits(lst, len(current))
        rep.skipped += bad
        new = current
        for e in sorted(kept, key=lambda e: (e.start, e.end), reverse=True):
            new = new[:e.start] + e.replacement + new[e.end:]
        m = re.compile(rb"(?im)^Subject:[^\r\n]*(\r?\n[ \t][^\r\n]*)*").search(raw, 0, _headers(raw, 0, len(raw))[1])
        if m is None:
            rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "en-tête introuvable"} for e in kept]
            return
        if new.isascii() and len(new) < 900:
            line = b"Subject: " + new.encode("ascii")
        else:
            line = Header(new, "utf-8", header_name="Subject").encode(linesep=nl.decode()).encode("ascii")
            line = b"Subject: " + line
        replacements.append((m.start(), m.end(), line))
        rep.applied += [e.suggestion_id for e in kept]

    def verify(self, out: Path) -> None:
        raw, root, _ = self._load(out)
        self._bodies(raw, root)
