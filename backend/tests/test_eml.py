"""Courriels EML : objet, corps texte et HTML, réencodage de la seule partie corrigée."""

import email
import email.policy
from dataclasses import asdict
from email.message import EmailMessage

import pytest

from correcteur.documents.base import DocumentError, Edit
from correcteur.documents.detect import sniff
from correcteur.documents.eml_adapter import EmlAdapter

A = EmlAdapter()

PLAIN = ("Bonjour,\n\nLes dossier ont été transmis hier. Merci de\nconfirmer leur réception.\n\n"
         "> Ancien message cité avec une fote\n\nCordialement,\n-- \nService des archives\n")
HTML = ("<html><body><p>Bonjour,</p><p>Les dossier ont été transmis hier. Merci de confirmer leur réception.</p>"
        "<blockquote><p>Cité</p></blockquote><p>Cordialement,</p></body></html>")


def _message(tmp_path, alternative=True, subject="Transmision des dossiers", attach=True, cte=None):
    m = EmailMessage()
    m["From"] = "Agent <agent@exemple.fr>"
    m["To"] = "service@exemple.fr"
    m["Subject"] = subject
    m["Date"] = "Mon, 07 Dec 2026 09:00:00 +0100"
    m.set_content(PLAIN, cte=cte) if cte else m.set_content(PLAIN)
    if alternative:
        m.add_alternative(HTML, subtype="html")
    if attach:
        m.add_attachment(b"%PDF-1.4 binaire", maintype="application", subtype="pdf", filename="annexe.pdf")
    path = tmp_path / "message.eml"
    path.write_bytes(m.as_bytes(policy=email.policy.SMTP))
    return path


def _edits(ex, pairs):
    edits = {}
    for s in ex.segments:
        for old, new in pairs:
            i = s.text.find(old)
            if i >= 0:
                edits.setdefault(s.id, []).append(Edit(i, i + len(old), new, f"{s.id}:{old}"))
    return edits


def test_detection_et_extraction(tmp_path):
    src = _message(tmp_path)
    assert sniff(src, "message.eml") == "eml"
    ex = A.extract(src)
    texts = [s.text for s in ex.segments]
    assert texts[0] == "Transmision des dossiers" and ex.segments[0].label == "Objet"
    # Version HTML analysée (la version texte, doublon, reçoit les corrections) ; citation écartée.
    assert "Les dossier ont été transmis hier. Merci de confirmer leur réception." in texts
    assert "Cité" in texts  # contenu HTML d'une citation : analysé comme le reste de la page
    assert any(w.code == "eml-alternative" for w in ex.warnings)
    assert any("pièces jointes (1)" in n for n in ex.not_analyzed)


def test_texte_seul_paragraphes_et_citations(tmp_path):
    ex = A.extract(_message(tmp_path, alternative=False, attach=False))
    texts = [s.text for s in ex.segments]
    assert "Les dossier ont été transmis hier. Merci de\nconfirmer leur réception." in texts
    assert not any("fote" in t for t in texts) and "-- " not in texts


@pytest.mark.parametrize("cte", [None, "quoted-printable", "base64", "8bit"])
def test_correction_objet_corps_et_version_texte(tmp_path, cte):
    src = _message(tmp_path, cte=cte)
    ex = A.extract(src)
    out = tmp_path / "corrige.eml"
    rep = A.apply(src, _edits(ex, [("Transmision", "Transmission"), ("Les dossier", "Les dossiers")]), out,
                  {s.id: asdict(s) for s in ex.segments})
    A.verify(out)
    assert len(rep.applied) == 2 and not rep.skipped and not [w for w in rep.warnings if w.level != "information"]
    msg = email.message_from_bytes(out.read_bytes(), policy=email.policy.default)
    assert msg["Subject"] == "Transmission des dossiers"
    plain = msg.get_body(("plain",)).get_content()
    html = msg.get_body(("html",)).get_content()
    assert "Les dossiers ont été transmis" in plain and "Les dossiers ont été transmis" in html
    assert "fote" in plain  # texte cité inchangé
    # Pièce jointe et en-têtes recopiés à l'identique.
    att = next(msg.iter_attachments())
    assert att.get_content() == b"%PDF-1.4 binaire" and msg["From"] == "Agent <agent@exemple.fr>"
    before, after = src.read_bytes(), out.read_bytes()
    tail = before[before.index(b"annexe.pdf") - 200:]
    assert tail in after


def test_seules_les_parties_corrigees_changent(tmp_path):
    src = _message(tmp_path, alternative=False)
    ex = A.extract(src)
    out = tmp_path / "c.eml"
    A.apply(src, _edits(ex, [("Les dossier", "Les dossiers")]), out, {s.id: asdict(s) for s in ex.segments})
    before, after = src.read_bytes(), out.read_bytes()
    i = before.index(b"Les dossier")
    assert after[:i] == before[:i] and after.endswith(before[before.index(b"Cordialement"):])


def test_objet_non_ascii(tmp_path):
    src = _message(tmp_path, subject="Réunion de demain : orde du jour", alternative=False, attach=False)
    ex = A.extract(src)
    out = tmp_path / "c.eml"
    A.apply(src, _edits(ex, [("orde", "ordre")]), out, {s.id: asdict(s) for s in ex.segments})
    msg = email.message_from_bytes(out.read_bytes(), policy=email.policy.default)
    assert msg["Subject"] == "Réunion de demain : ordre du jour"


def test_message_chiffre_refuse(tmp_path):
    raw = (b"From: a@b.fr\nSubject: x\nMIME-Version: 1.0\nContent-Type: application/pkcs7-mime; "
           b"smime-type=enveloped-data; name=smime.p7m\nContent-Transfer-Encoding: base64\n\nMIAGCSqGSIb3DQEHA6CAMIAC\n")
    path = tmp_path / "c.eml"
    path.write_bytes(raw)
    with pytest.raises(DocumentError, match="chiffrés"):
        A.extract(path)
