"""Add a "草稿" (draft) watermark to a docx document before PDF conversion."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml import parse_xml

WATERMARK_TEXT = "草稿"

_WATERMARK_XML = (
    '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:v="urn:schemas-microsoft-com:vml" '
    'xmlns:o="urn:schemas-microsoft-com:office:office">'
    "<w:pPr><w:jc w:val=\"center\"/></w:pPr>"
    "<w:r><w:rPr><w:noProof/></w:rPr><w:pict>"
    '<v:shape id="CH_DraftWatermark" o:spid="_x0000_s2049" '
    'style="position:absolute;margin-left:0;margin-top:0;width:420pt;height:120pt;'
    "rotation:315;z-index:-251658752;mso-position-horizontal:center;"
    "mso-position-horizontal-relative:margin;mso-position-vertical:center;"
    'mso-position-vertical-relative:margin" fillcolor="#d9d9d9" stroked="f">'
    '<v:textbox inset="0,0,0,0"><w:txbxContent>'
    '<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:rPr>'
    '<w:color w:val="BFBFBF"/><w:sz w:val="96"/><w:b/>'
    "</w:rPr><w:t>" + WATERMARK_TEXT + "</w:t></w:r></w:p>"
    "</w:txbxContent></v:textbox></v:shape>"
    "</w:pict></w:r></w:p>"
)


def add_draft_watermark(docx_path: Path) -> Path:
    """Write the draft watermark into every section header of the document."""
    document = Document(str(docx_path))
    for section in document.sections:
        header = section.header
        header.is_linked_to_previous = False
        header._element.append(parse_xml(_WATERMARK_XML))
    document.save(str(docx_path))
    return docx_path
