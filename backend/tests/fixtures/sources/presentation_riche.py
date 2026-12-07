"""Produit ``tests/fixtures/presentation-riche.pptx`` (jeu d'essai, fautes volontaires).

Outil de développement seulement (python-pptx et XlsxWriter, non requis par le projet) :
    python presentation_riche.py ../presentation-riche.pptx

Contenu : masque avec une zone de texte fixe ; diapositive 1 avec un titre, une zone de texte
étroite (essai de débordement) et un graphique en barres (titre, nom de série, catégories,
classeur incorporé) ; diapositive 2 avec un diagramme SmartArt (données et dessin mis en cache).
"""

import io
import sys
import zipfile

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Emu, Inches, Pt

prs = Presentation()
master = prs.slide_master
s1 = prs.slides.add_slide(prs.slide_layouts[5])  # titre seul
# Zone de texte fixe du masque (affichée sur toutes les diapositives) : créée puis déplacée dans le masque.
box = s1.shapes.add_textbox(Inches(0.3), Inches(7.0), Inches(6), Inches(0.4))
box.name = "Mention"
box.text_frame.text = "Document de travail confidenciel"
el = box._element
el.getparent().remove(el)
el.nvSpPr.cNvPr.id = 100
master.shapes._spTree.append(el)

s1.shapes.title.text = "Bilan anuel du service"
narrow = s1.shapes.add_textbox(Inches(0.5), Inches(1.6), Inches(2.2), Inches(0.75))
narrow.name = "Encadré"
narrow.text_frame.word_wrap = True
narrow.text_frame.auto_size = MSO_AUTO_SIZE.NONE  # taille fixe : essai de débordement
narrow.text_frame.text = "Les équipe ont progressé"
narrow.text_frame.paragraphs[0].runs[0].font.size = Pt(18)
data = CategoryChartData()
data.categories = ["Janvier", "Févier", "Mars"]
data.add_series("Dépences", (12.0, 15.5, 9.0))
gf = s1.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(3), Inches(1.5), Inches(6), Inches(4.5), data)
gf.chart.has_title = True
gf.chart.chart_title.text_frame.text = "Répartition des dépences"

s2 = prs.slides.add_slide(prs.slide_layouts[5])
s2.shapes.title.text = "Organisation"
buf = io.BytesIO()
prs.save(buf)

# --- SmartArt : parties écrites à la main (python-pptx ne sait pas en produire) ---------------
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
DGM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
DSP = "http://schemas.microsoft.com/office/drawing/2008/diagram"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
items = [("{1}", "Direction générale"), ("{2}", "Servise des ressources"), ("{3}", "Pôle numérique")]
pts = "".join(
    f'<dgm:pt modelId="{m}"><dgm:prSet/><dgm:spPr/><dgm:t><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="fr-FR"/>'
    f'<a:t>{t}</a:t></a:r></a:p></dgm:t></dgm:pt>' for m, t in items)
cxns = "".join(f'<dgm:cxn modelId="{{c{k}}}" srcId="{{0}}" destId="{m}" srcOrd="{k}" destOrd="0"/>'
               for k, (m, _) in enumerate(items))
data_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<dgm:dataModel xmlns:dgm="{DGM}" '
            f'xmlns:a="{A}" xmlns:r="{R}"><dgm:ptLst><dgm:pt modelId="{{0}}" type="doc"><dgm:prSet/><dgm:spPr/>'
            f'<dgm:t><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="fr-FR"/></a:p></dgm:t></dgm:pt>{pts}'
            f'</dgm:ptLst><dgm:cxnLst>{cxns}</dgm:cxnLst><dgm:bg/><dgm:whole/><dgm:extLst><a:ext '
            f'uri="http://schemas.microsoft.com/office/drawing/2008/diagram"><dsp:dataModelExt xmlns:dsp="{DSP}" '
            f'relId="rId6" minVer="http://schemas.openxmlformats.org/drawingml/2006/diagram"/></a:ext></dgm:extLst>'
            f'</dgm:dataModel>')
shapes = ""
for k, (m, t) in enumerate(items):
    x = 300000 + k * 2900000
    shapes += (f'<dsp:sp modelId="{{s{k}}}"><dsp:nvSpPr><dsp:cNvPr id="0" name=""/><dsp:cNvSpPr/></dsp:nvSpPr>'
               f'<dsp:spPr><a:xfrm><a:off x="{x}" y="300000"/><a:ext cx="2600000" cy="1300000"/></a:xfrm>'
               f'<a:prstGeom prst="roundRect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="4472C4"/>'
               f'</a:solidFill></dsp:spPr><dsp:style><a:lnRef idx="0"><a:scrgbClr r="0" g="0" b="0"/></a:lnRef>'
               f'<a:fillRef idx="1"><a:scrgbClr r="0" g="0" b="0"/></a:fillRef><a:effectRef idx="0">'
               f'<a:scrgbClr r="0" g="0" b="0"/></a:effectRef><a:fontRef idx="minor"><a:schemeClr val="lt1"/>'
               f'</a:fontRef></dsp:style><dsp:txBody><a:bodyPr anchor="ctr"/><a:lstStyle/><a:p><a:pPr algn="ctr"/>'
               f'<a:r><a:rPr lang="fr-FR" sz="1800"><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></a:rPr>'
               f'<a:t>{t}</a:t></a:r></a:p></dsp:txBody><dsp:txXfrm><a:off x="{x}" y="300000"/>'
               f'<a:ext cx="2600000" cy="1300000"/></dsp:txXfrm></dsp:sp>')
    shapes = shapes.replace(f'modelId="{{s{k}}}"', f'modelId="{m}"')
drawing_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<dsp:drawing xmlns:dgm="{DGM}" '
               f'xmlns:dsp="{DSP}" xmlns:a="{A}"><dsp:spTree><dsp:nvGrpSpPr><dsp:cNvPr id="0" name=""/>'
               f'<dsp:cNvGrpSpPr/></dsp:nvGrpSpPr><dsp:grpSpPr/>{shapes}</dsp:spTree></dsp:drawing>')
layout_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<dgm:layoutDef xmlns:dgm="{DGM}" '
              f'xmlns:a="{A}" uniqueId="urn:microsoft.com/office/officeart/2005/8/layout/default"><dgm:title val=""/>'
              f'<dgm:desc val=""/><dgm:layoutNode name="diagram"><dgm:alg type="snake"/><dgm:shape/>'
              f'<dgm:presOf/><dgm:forEach name="Name0" axis="ch" ptType="node"><dgm:layoutNode name="node">'
              f'<dgm:alg type="tx"/><dgm:shape type="rect" r:blip="" xmlns:r="{R}"/><dgm:presOf axis="desOrSelf" '
              f'ptType="node"/></dgm:layoutNode></dgm:forEach></dgm:layoutNode></dgm:layoutDef>')
qs_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<dgm:styleDef xmlns:dgm="{DGM}" '
          f'xmlns:a="{A}" uniqueId="urn:microsoft.com/office/officeart/2005/8/quickstyle/simple1"><dgm:title val=""/>'
          f'<dgm:desc val=""/><dgm:scene3d><a:camera prst="orthographicFront"/><a:lightRig rig="threePt" dir="t"/>'
          f'</dgm:scene3d><dgm:styleLbl name="node1"><dgm:scene3d><a:camera prst="orthographicFront"/>'
          f'<a:lightRig rig="threePt" dir="t"/></dgm:scene3d><dgm:sp3d/><dgm:txPr/><dgm:style><a:lnRef idx="2">'
          f'<a:scrgbClr r="0" g="0" b="0"/></a:lnRef><a:fillRef idx="1"><a:scrgbClr r="0" g="0" b="0"/></a:fillRef>'
          f'<a:effectRef idx="0"><a:scrgbClr r="0" g="0" b="0"/></a:effectRef><a:fontRef idx="minor">'
          f'<a:schemeClr val="lt1"/></a:fontRef></dgm:style></dgm:styleLbl></dgm:styleDef>')
col_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<dgm:colorsDef xmlns:dgm="{DGM}" '
           f'xmlns:a="{A}" uniqueId="urn:microsoft.com/office/officeart/2005/8/colors/accent1_2"><dgm:title val=""/>'
           f'<dgm:desc val=""/><dgm:styleLbl name="node1"><dgm:fillClrLst meth="repeat"><a:schemeClr val="accent1"/>'
           f'</dgm:fillClrLst><dgm:linClrLst meth="repeat"><a:schemeClr val="lt1"/></dgm:linClrLst>'
           f'<dgm:effectClrLst/><dgm:txLinClrLst/><dgm:txFillClrLst meth="repeat"><a:schemeClr val="lt1"/>'
           f'</dgm:txFillClrLst><dgm:txEffectClrLst/></dgm:styleLbl></dgm:colorsDef>')
frame = (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="10" name="Diagramme 1"/><p:cNvGraphicFramePr/><p:nvPr/>'
         f'</p:nvGraphicFramePr><p:xfrm><a:off x="457200" y="1600200"/><a:ext cx="8229600" cy="1900000"/></p:xfrm>'
         f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/diagram">'
         f'<dgm:relIds xmlns:dgm="{DGM}" r:dm="rId10" r:lo="rId11" r:qs="rId12" r:cs="rId13"/></a:graphicData>'
         f'</a:graphic></p:graphicFrame>')
rels_add = (f'<Relationship Id="rId10" Type="{RT}diagramData" Target="../diagrams/data1.xml"/>'
            f'<Relationship Id="rId11" Type="{RT}diagramLayout" Target="../diagrams/layout1.xml"/>'
            f'<Relationship Id="rId12" Type="{RT}diagramQuickStyle" Target="../diagrams/quickStyle1.xml"/>'
            f'<Relationship Id="rId13" Type="{RT}diagramColors" Target="../diagrams/colors1.xml"/>'
            f'<Relationship Id="rId14" Type="http://schemas.microsoft.com/office/2007/relationships/diagramDrawing" '
            f'Target="../diagrams/drawing1.xml"/>')
ct_add = ('<Override PartName="/ppt/diagrams/data1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
          'drawingml.diagramData+xml"/><Override PartName="/ppt/diagrams/layout1.xml" ContentType="application/'
          'vnd.openxmlformats-officedocument.drawingml.diagramLayout+xml"/><Override PartName="/ppt/diagrams/'
          'quickStyle1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.diagramStyle+xml"/>'
          '<Override PartName="/ppt/diagrams/colors1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
          'drawingml.diagramColors+xml"/><Override PartName="/ppt/diagrams/drawing1.xml" ContentType="application/'
          'vnd.ms-office.drawingml.diagramDrawing+xml"/>')
data_xml = data_xml.replace('relId="rId6"', 'relId="rId14"')

src = zipfile.ZipFile(buf)
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as out:
    for info in src.infolist():
        b = src.read(info.filename)
        if info.filename == "ppt/slides/slide2.xml":
            b = b.replace(b"</p:spTree>", frame.encode() + b"</p:spTree>")
        elif info.filename == "ppt/slides/_rels/slide2.xml.rels":
            b = b.replace(b"</Relationships>", rels_add.encode() + b"</Relationships>")
        elif info.filename == "[Content_Types].xml":
            b = b.replace(b"</Types>", ct_add.encode() + b"</Types>")
        out.writestr(info, b)
    for name, xml in [("data1", data_xml), ("drawing1", drawing_xml), ("layout1", layout_xml),
                      ("quickStyle1", qs_xml), ("colors1", col_xml)]:
        out.writestr(f"ppt/diagrams/{name}.xml", xml)
_ = Emu
