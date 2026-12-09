"""Fabrication de documents Office de test, construits à la main pour couvrir les cas difficiles."""

from __future__ import annotations

import zipfile
from pathlib import Path

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Default Extension="png" ContentType="image/png"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>
<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/>
<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://exemple.fr" TargetMode="External"/>
</Relationships>"""

NS = (f'xmlns:w="{W_NS}" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
      'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:v="urn:schemas-microsoft-com:vml" mc:Ignorable="wps"')

BODY = """
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Rapport anuel</w:t></w:r></w:p>
<w:p w:rsidR="00AB12CD"><w:r><w:rPr><w:b/></w:rPr><w:t>Les enf</w:t></w:r><w:r><w:t>ant jouent</w:t></w:r><w:r><w:t xml:space="preserve"> dans le jardin.</w:t></w:r><w:r><w:tab/><w:t>Fin.</w:t></w:r></w:p>
<w:p><w:r><w:t xml:space="preserve">Page </w:t></w:r><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>erreurr</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r><w:r><w:t xml:space="preserve"> du documment.</w:t></w:r></w:p>
<w:p><w:hyperlink r:id="rId5"><w:r><w:t>Le sitte officiel</w:t></w:r></w:hyperlink><w:r><w:t xml:space="preserve"> est a jour.</w:t></w:r></w:p>
<w:p><w:ins w:id="1" w:author="X"><w:r><w:t>Texte insérré.</w:t></w:r></w:ins><w:del w:id="2" w:author="X"><w:r><w:delText>Texte suprimé.</w:delText></w:r></w:del></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Cellule un</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Les chat dorment.</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
<w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:anchor><a:graphic><a:graphicData><wps:wsp><wps:txbx><w:txbxContent><w:p><w:r><w:t>Zone de texte avec un eror.</w:t></w:r></w:p></w:txbxContent></wps:txbx></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice><mc:Fallback><w:pict><v:shape><v:textbox><w:txbxContent><w:p><w:r><w:t>Zone de texte avec un eror.</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></mc:Fallback></mc:AlternateContent></w:r><w:r><w:t>Après la zone.</w:t></w:r></w:p>
<w:p><w:r><w:t>Note</w:t></w:r><w:r><w:footnoteReference w:id="1"/></w:r><w:r><w:t xml:space="preserve"> ici.</w:t></w:r></w:p>
<w:sectPr><w:headerReference w:type="default" r:id="rId1"/></w:sectPr>
"""


def make_docx(path: Path, body: str = BODY, extra: dict[str, str] | None = None) -> Path:
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {NS}><w:body>{body}</w:body></w:document>'
    header = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:hdr {NS}><w:p><w:r><w:t>Ministère de l’exemple — note interne</w:t></w:r></w:p></w:hdr>'
    notes = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:footnotes {NS}>'
             '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
             '<w:footnote w:id="1"><w:p><w:r><w:t>Une note de bas de page mal ortographiée.</w:t></w:r></w:p></w:footnote>'
             '</w:footnotes>')
    settings = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:settings {NS}><w:trackRevisions/></w:settings>'
    files = {
        "[Content_Types].xml": CT, "_rels/.rels": RELS, "word/document.xml": doc,
        "word/_rels/document.xml.rels": DOC_RELS, "word/header1.xml": header, "word/footnotes.xml": notes,
        "word/settings.xml": settings, "word/media/image1.png": b"\x89PNG\r\n\x1a\nimage-de-test",
        **(extra or {}),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


# --- PowerPoint -------------------------------------------------------------------------------

P_NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def _sp(name: str, paras: str, ph: str | None = None, sid: int = 2) -> str:
    phx = f'<p:nvPr><p:ph type="{ph}"/></p:nvPr>' if ph else "<p:nvPr/>"
    # Géométrie explicite : sans elle, LibreOffice rend les zones avec une largeur nulle.
    geo = (f'<p:spPr><a:xfrm><a:off x="457200" y="{457200 + (sid - 2) * 1000000}"/>'
           '<a:ext cx="8229600" cy="900000"/></a:xfrm></p:spPr>')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr/>{phx}</p:nvSpPr>{geo}'
            f'<p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>')


def _slide(body: str, hidden: bool = False) -> str:
    show = ' show="0"' if hidden else ""
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:sld {P_NS}{show}><p:cSld><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
            f'{body}</p:spTree></p:cSld></p:sld>')


SLIDE1 = _slide(
    _sp("Titre 1", '<a:p><a:r><a:rPr lang="fr-FR"/><a:t>Rapport anuel</a:t></a:r></a:p>', "title")
    + _sp("Contenu 2",
          # « les enfant » à cheval sur deux runs dont la langue diffère seulement (même mise en forme visuelle).
          '<a:p><a:r><a:rPr lang="fr-FR" dirty="0"/><a:t>Il voit les enf</a:t></a:r>'
          '<a:r><a:rPr lang="fr-FR"/><a:t>ant jouer.</a:t></a:r></a:p>'
          '<a:p><a:r><a:rPr lang="fr-FR"/><a:t>Premiere ligne</a:t></a:r><a:br><a:rPr lang="fr-FR"/></a:br>'
          '<a:r><a:rPr lang="fr-FR"/><a:t>seconde ligne.</a:t></a:r></a:p>'
          '<a:p><a:r><a:rPr lang="fr-FR"/><a:t>Page </a:t></a:r>'
          '<a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum"><a:rPr lang="fr-FR"/><a:t>1</a:t></a:fld>'
          '<a:r><a:rPr lang="fr-FR"/><a:t> sur dix</a:t></a:r></a:p>'
          '<a:p><a:endParaRPr lang="fr-FR"/></a:p>', None, 3)
    + '<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="Tableau 3"/><p:cNvGraphicFramePr/><p:nvPr/>'
      '</p:nvGraphicFramePr><p:xfrm/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
      '<a:tbl><a:tr h="0"><a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:rPr lang="fr-FR"/><a:t>Cellule correcte.</a:t></a:r></a:p>'
      '</a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
)
SLIDE2 = _slide(_sp("Titre 1", '<a:p><a:r><a:rPr lang="fr-FR" b="1"/><a:t>Diapo cachée</a:t></a:r></a:p>', "title"),
                hidden=True)
NOTES1 = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:notes {P_NS}><p:cSld><p:spTree>'
          '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
          + _sp("Notes 2", '<a:p><a:r><a:rPr lang="fr-FR"/><a:t>Penser a remercier.</a:t></a:r></a:p>', "body")
          + _sp("Numéro 3", '<a:p><a:fld id="{X}" type="slidenum"><a:t>1</a:t></a:fld></a:p>', "sldNum", 4)
          + '</p:spTree></p:cSld></p:notes>')

PPTX_PARTS = {
    "[Content_Types].xml": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        'presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        'presentationml.slide+xml"/>'
        '<Override PartName="/ppt/slides/slide2.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        'presentationml.slide+xml"/>'
        '<Override PartName="/ppt/notesSlides/notesSlide1.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.presentationml.notesSlide+xml"/></Types>'),
    "_rels/.rels": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{R}officeDocument" Target="ppt/presentation.xml"/></Relationships>'),
    # Ordre de présentation volontairement inverse de l'ordre des fichiers.
    "ppt/presentation.xml": (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:presentation {P_NS}>'
        '<p:sldIdLst><p:sldId id="256" r:id="rId3"/><p:sldId id="257" r:id="rId2"/></p:sldIdLst>'
        '<p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'),
    "ppt/_rels/presentation.xml.rels": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId2" Type="{R}slide" Target="slides/slide2.xml"/>'
        f'<Relationship Id="rId3" Type="{R}slide" Target="slides/slide1.xml"/></Relationships>'),
    "ppt/slides/slide1.xml": SLIDE1,
    "ppt/slides/slide2.xml": SLIDE2,
    "ppt/slides/_rels/slide1.xml.rels": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{R}notesSlide" Target="../notesSlides/notesSlide1.xml"/></Relationships>'),
    "ppt/notesSlides/notesSlide1.xml": NOTES1,
    "ppt/charts/chart1.xml": '<?xml version="1.0"?><c:chartSpace xmlns:c="urn:x"/>',
}


def make_pptx(path: Path, parts: dict[str, str] | None = None) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in {**PPTX_PARTS, **(parts or {})}.items():
            zf.writestr(name, data)
    return path


# --- Excel ------------------------------------------------------------------------------------

X_NS = ('xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
SST = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<sst {X_NS} count="7" uniqueCount="6">'
       '<si><t>Libellé</t></si>'                                         # 0
       '<si><t xml:space="preserve">Les agent ont travailler. </t></si>'   # 1 (deux cellules)
       '<si><t>SNCF</t></si>'                                            # 2 sigle : ignoré
       '<si><r><rPr><b/></rPr><t>Rap</t></r><r><rPr><b/></rPr><t>ort final</t></r>'
       '<rPh sb="0" eb="1"><t>ラポ</t></rPh></si>'                          # 3 texte enrichi + phonétique
       '<si><t>Feuille cachée avec une faute: oui</t></si>'                # 4
       '<si><t>Inutilisée</t></si>'                                       # 5 jamais référencée
       '</sst>')
SHEET1 = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet {X_NS}><sheetData>'
          '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>2</v></c><c r="C1"><v>12.5</v></c></row>'
          '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2" t="str"><f>A2&amp;"x"</f><v>Les agent x</v></c>'
          '<c r="C2" t="inlineStr"><is><t>Un texte en ligne avec un eror.</t></is></c></row>'
          '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3" t="s"><v>1</v></c></row>'
          '</sheetData><sheetProtection sheet="1"/></worksheet>')
SHEET2 = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet {X_NS}><sheetData>'
          '<row r="1"><c r="A1" t="s"><v>4</v></c></row></sheetData></worksheet>')

XLSX_PARTS = {
    "[Content_Types].xml": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        'spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        'spreadsheetml.sharedStrings+xml"/></Types>'),
    "_rels/.rels": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{R}officeDocument" Target="xl/workbook.xml"/></Relationships>'),
    "xl/workbook.xml": (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook {X_NS}><sheets>'
        '<sheet name="Synthèse" sheetId="1" r:id="rId1"/>'
        '<sheet name="Archives" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>'),
    "xl/_rels/workbook.xml.rels": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{R}worksheet" Target="worksheets/sheet1.xml"/>'
        f'<Relationship Id="rId2" Type="{R}worksheet" Target="worksheets/sheet2.xml"/>'
        f'<Relationship Id="rId3" Type="{R}sharedStrings" Target="sharedStrings.xml"/></Relationships>'),
    "xl/worksheets/sheet1.xml": SHEET1,
    "xl/worksheets/sheet2.xml": SHEET2,
    "xl/sharedStrings.xml": SST,
}


def make_xlsx(path: Path, parts: dict[str, str] | None = None) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in {**XLSX_PARTS, **(parts or {})}.items():
            zf.writestr(name, data)
    return path


# --- OpenDocument -----------------------------------------------------------------------------

O_NS = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
        'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
        'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
        'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0" '
        'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" office:version="1.3"')
ODF_MIME = {"odt": "application/vnd.oasis.opendocument.text",
            "odp": "application/vnd.oasis.opendocument.presentation",
            "ods": "application/vnd.oasis.opendocument.spreadsheet"}


def _odf_doc(body: str) -> str:
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document-content {O_NS}>'
            f'<office:body>{body}</office:body></office:document-content>')


ODT_CONTENT = _odf_doc(
    '<office:text>'
    '<text:h text:outline-level="1">Rapport anuel</text:h>'
    # « enfant » coupé entre le texte direct et un span ; une note au milieu.
    '<text:p text:style-name="P1">Il voit les enf<text:span text:style-name="T1">ant</text:span> jouer'
    '<text:note text:id="n1" text:note-class="footnote"><text:note-citation>1</text:note-citation>'
    '<text:note-body><text:p>Une note avec un eror.</text:p></text:note-body></text:note>.</text:p>'
    '<text:p>Page <text:page-number>3</text:page-number> sur<text:s text:c="2"/>dix<text:tab/>fin.</text:p>'
    '<text:p>Lien <text:a xlink:href="https://exemple.fr">vers le sitte</text:a> officiel.</text:p>'
    '<text:p>Texte\n   mal   normalisé avec une eror.</text:p>'
    '<table:table table:name="Tableau1"><table:table-row><table:table-cell><text:p>Case A</text:p>'
    '</table:table-cell><table:table-cell><text:p>Les agent ont travailler.</text:p></table:table-cell>'
    '</table:table-row></table:table>'
    '<text:table-of-content><text:index-body><text:index-title><text:p>Sommaire anuel</text:p></text:index-title>'
    '<text:p>1 Rapport anuel<text:tab/>1</text:p><text:p>Rapport anuel détaillé<text:tab/>2</text:p></text:index-body>'
    '</text:table-of-content>'
    '<text:tracked-changes><text:changed-region text:id="c1"><text:deletion><text:p>Texte suprimé</text:p>'
    '</text:deletion></text:changed-region></text:tracked-changes>'
    '<text:p><office:annotation><text:p>Commentaire avec faute</text:p></office:annotation>Fin du documment.</text:p>'
    '</office:text>')
ODT_STYLES = (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document-styles {O_NS}><office:styles/>'
              '<office:automatic-styles><style:page-layout style:name="pm1"/></office:automatic-styles>'
              '<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="pm1">'
              '<style:header><text:p>Ministère des financces</text:p></style:header></style:master-page>'
              '</office:master-styles></office:document-styles>')

ODS_CONTENT = _odf_doc(
    '<office:spreadsheet><table:table table:name="Synthèse">'
    '<table:table-row><table:table-cell office:value-type="string"><text:p>Libellé</text:p></table:table-cell>'
    '<table:table-cell office:value-type="float" office:value="12.5"><text:p>12,5</text:p></table:table-cell>'
    '<table:table-cell office:value-type="string"><text:p>SNCF</text:p></table:table-cell></table:table-row>'
    '<table:table-row table:number-rows-repeated="2"><table:table-cell table:number-columns-repeated="2" '
    'office:value-type="string"><text:p>Les agent sont satisfait</text:p></table:table-cell></table:table-row>'
    '<table:table-row><table:table-cell table:formula="of:=A1&amp;&quot;x&quot;" office:value-type="string">'
    '<text:p>Libellé erreurr</text:p></table:table-cell><table:covered-table-cell/>'
    '<table:table-cell office:value-type="string"><text:p>Ligne une</text:p><text:p>Ligne deuxx</text:p>'
    '</table:table-cell></table:table-row>'
    '</table:table></office:spreadsheet>')

ODP_CONTENT = _odf_doc(
    '<office:presentation>'
    '<draw:page draw:name="page1">'
    '<draw:frame presentation:class="title" draw:name="Titre"><draw:text-box><text:p>Bilan anuel</text:p>'
    '</draw:text-box></draw:frame>'
    '<draw:frame presentation:class="outline"><draw:text-box><text:list><text:list-item>'
    '<text:p>Les agent ont travailler.</text:p></text:list-item></text:list></draw:text-box></draw:frame>'
    '<draw:frame presentation:class="page-number"><draw:text-box><text:p><text:page-number>1</text:page-number>'
    '</text:p></draw:text-box></draw:frame>'
    '<presentation:notes><draw:page-thumbnail/><draw:frame presentation:class="notes"><draw:text-box>'
    '<text:p>Penser a remercier.</text:p></draw:text-box></draw:frame></presentation:notes>'
    '</draw:page>'
    '<draw:page draw:name="page2"><draw:custom-shape draw:name="Forme"><text:p>Seconde diapo</text:p>'
    '</draw:custom-shape></draw:page>'
    '</office:presentation>')


def make_odf(path: Path, kind: str, content: str, styles: str | None = None,
             extra: dict[str, str] | None = None) -> Path:
    manifest = ('<?xml version="1.0" encoding="UTF-8"?>\n<manifest:manifest '
                'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.3">'
                f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{ODF_MIME[kind]}"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                + ('<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
                   if styles else '')
                + '</manifest:manifest>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(zipfile.ZipInfo("mimetype"), ODF_MIME[kind], compress_type=zipfile.ZIP_STORED)
        zf.writestr("content.xml", content)
        if styles:
            zf.writestr("styles.xml", styles)
        extra = extra or {}
        zf.writestr("META-INF/manifest.xml", extra.pop("META-INF/manifest.xml", manifest))
        for k, v in extra.items():
            zf.writestr(k, v)
    return path


# --- EPUB ---------------------------------------------------------------------------------------

EPUB_CH1 = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="fr">
<head><title>Chapitre premier</title><link rel="stylesheet" href="style.css"/></head>
<body>
  <h1>Le dépard</h1>
  <p>Les voyageur sont <em>arrivés</em> au port&#160;; la mer était calme.</p>
  <p>Ils ont pris le bateau &amp; le train.</p>
</body>
</html>
"""
EPUB_CH2 = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" lang="fr"><head><title>Deux</title></head>
<body><h2>Le retour</h2><p>Ils sont rentrés le lendemin.</p><pre>code &lt;ignoré&gt;</pre></body></html>
"""
EPUB_NAV = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Table</title></head>
<body><nav epub:type="toc"><ol><li><a href="ch1.xhtml">Le dépard</a></li><li><a href="ch2.xhtml">Le retour</a></li>
</ol></nav></body></html>
"""
EPUB_OPF = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:uuid:1</dc:identifier>
<dc:title>Récit</dc:title><dc:language>fr</dc:language><meta property="dcterms:modified">2026-01-01T00:00:00Z</meta>
</metadata>
<manifest>
<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
<item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>
<item id="c2" href="ch2.xhtml" media-type="application/xhtml+xml"/>
<item id="css" href="style.css" media-type="text/css"/>
</manifest>
<spine><itemref idref="c1"/><itemref idref="c2"/></spine>
</package>
"""
EPUB_PARTS = {
    "META-INF/container.xml": (
        '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        '</rootfiles></container>'),
    "OEBPS/content.opf": EPUB_OPF,
    "OEBPS/nav.xhtml": EPUB_NAV,
    "OEBPS/ch1.xhtml": EPUB_CH1,
    "OEBPS/ch2.xhtml": EPUB_CH2,
    "OEBPS/style.css": "p { text-indent: 1em; }",
}


def make_epub(path: Path, parts: dict[str, str | bytes] | None = None) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")  # en tête, non compressé
        for name, data in {**EPUB_PARTS, **(parts or {})}.items():
            zf.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
    return path
