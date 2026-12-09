"""Build the fictional sample DOCX templates shipped with this order.

Run from the repository root:
    python scripts/build_sample_templates.py

The generator is deterministic: re-running it recreates exactly the same four
docx files under app/templates/ (quote v1, contract v1, contract v2 draft,
approval record v1).
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = PROJECT_ROOT / "app" / "templates"

FONT_NAME = "SimSun"
FONT_FALLBACK = "Microsoft YaHei"


def _apply_font(style, *, size: float, bold: bool = False) -> None:
    style.font.name = FONT_NAME
    style.font.size = Pt(size)
    style.font.bold = bold
    element = style.element
    rpr = element.get_or_add_rPr()
    fonts = rpr.get_or_add_rFonts()
    fonts.set(qn("w:eastAsia"), FONT_NAME)


def new_document(title: str, subtitle: str | None = None) -> Document:
    document = Document()
    normal = document.styles["Normal"]
    _apply_font(normal, size=10.5)
    section = document.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.4)

    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = heading.add_run(title)
    run.bold = True
    run.font.size = Pt(20)
    run.font.name = FONT_NAME
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT_NAME)

    if subtitle:
        note = document.add_paragraph()
        note.alignment = WD_ALIGN_PARAGRAPH.CENTER
        note_run = note.add_run(subtitle)
        note_run.font.size = Pt(9)
        note_run.font.color.rgb = None
    return document


def add_kv_paragraph(document: Document, label: str, value: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(2)
    label_run = paragraph.add_run(label)
    label_run.bold = True
    paragraph.add_run(value)


def add_table(document: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None):
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    header_cells = table.rows[0].cells
    for index, header in enumerate(headers):
        header_cells[index].text = ""
        run = header_cells[index].paragraphs[0].add_run(header)
        run.bold = True
        run.font.size = Pt(9.5)
    for values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(values):
            cells[index].text = ""
            run = cells[index].paragraphs[0].add_run(value)
            run.font.size = Pt(9.5)
    if widths:
        for row in table.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Cm(width)
    return table


def add_loop_row_start(table, columns: int, expression: str) -> None:
    cells = table.add_row().cells
    cells[0].text = ""
    cells[0].paragraphs[0].add_run("{%tr " + expression + " %}")
    for index in range(1, columns):
        cells[index].text = ""


def add_loop_row_end(table, columns: int, expression: str = "endfor") -> None:
    cells = table.add_row().cells
    cells[0].text = ""
    cells[0].paragraphs[0].add_run("{%tr " + expression + " %}")
    for index in range(1, columns):
        cells[index].text = ""


def build_quote() -> Path:
    document = new_document("会员空间招商报价单", "对外报价文件 · 金额单位：人民币元")
    add_kv_paragraph(document, "报价编号：", "{{ quote_no }}")
    add_kv_paragraph(document, "报价日期：", "{{ quote_date }}")
    add_kv_paragraph(document, "客户名称：", "{{ customer_name }}")
    add_kv_paragraph(document, "项目名称：", "{{ project_name }}")
    document.add_paragraph()

    table = add_table(
        document,
        ["产品 / 服务", "成交月租（元/月）", "租期（月）", "免租（月）"],
        [],
        widths=[8.2, 4.0, 2.4, 2.4],
    )
    add_loop_row_start(table, 4, "for item in items")
    row = table.add_row().cells
    row[0].text = ""
    row[0].paragraphs[0].add_run("{{ item.product_name }}").font.size = Pt(9.5)
    row[1].text = ""
    row[1].paragraphs[0].add_run("{{ item.monthly_rent_cents | money }}").font.size = Pt(9.5)
    row[2].text = ""
    row[2].paragraphs[0].add_run("{{ item.lease_months }}").font.size = Pt(9.5)
    row[3].text = ""
    row[3].paragraphs[0].add_run("{{ item.free_months }}").font.size = Pt(9.5)
    add_loop_row_end(table, 4)

    document.add_paragraph()
    summary = add_table(document, ["项目", "金额 / 数值"], [], widths=[8.0, 9.0])
    summary_rows = [
        ("租期合计", "{{ lease_months }} 个月"),
        ("免租合计", "{{ free_months }} 个月"),
        ("合同总额（元）", "{{ contract_total_cents | money }}"),
        ("押金（元）", "{{ deposit_cents | money }}"),
    ]
    for label, value in summary_rows:
        cells = summary.add_row().cells
        cells[0].text = ""
        cells[0].paragraphs[0].add_run(label).font.size = Pt(9.5)
        cells[1].text = ""
        cells[1].paragraphs[0].add_run(value).font.size = Pt(9.5)

    document.add_paragraph()
    add_kv_paragraph(document, "签发：", "{{ issuer }}")
    note = document.add_paragraph()
    note_run = note.add_run("说明：本报价单仅向客户提供，金额以人民币（元）计，有效期与付款方式以双方另行签署的合同为准。")
    note_run.font.size = Pt(8.5)
    note_run.italic = True

    target = TEMPLATE_DIR / "quote_v1.docx"
    document.save(str(target))
    return target


def build_contract(filename: str = "contract_v1.docx", revision_note: str = "") -> Path:
    document = new_document("会员空间招商合同", "示例模板 · 虚构数据")
    add_kv_paragraph(document, "合同编号：", "{{ contract_no }}")
    add_kv_paragraph(document, "签约日期：", "{{ sign_date }}")
    document.add_paragraph()
    add_kv_paragraph(document, "甲方（出租方）：", "{{ party_a }}")
    add_kv_paragraph(document, "乙方（承租方）：", "{{ party_b }}")
    document.add_paragraph()
    add_kv_paragraph(document, "租赁期限：", "{{ start_date }} 至 {{ end_date }}")
    add_kv_paragraph(document, "月租金（元/月）：", "{{ monthly_rent_cents | money }}（大写：{{ monthly_rent_cents | rmb_upper }}）")
    add_kv_paragraph(document, "押金（元）：", "{{ deposit_cents | money }}（大写：{{ deposit_cents | rmb_upper }}）")
    add_kv_paragraph(document, "免租期：", "{{ free_months }} 个月")
    add_kv_paragraph(document, "合同总额（元）：", "{{ contract_total_cents | money }}（大写：{{ contract_total_cents | rmb_upper }}）")
    document.add_paragraph()

    clauses = [
        ("第一条 租赁标的", "甲方将上述会员空间单元出租给乙方用于办公经营，乙方不得擅自改变用途。"),
        ("第二条 付款方式", "{{ payment_terms }}"),
        ("第三条 押金与退还", "乙方按约定支付押金，租赁期满且无违约情形时，甲方于 15 个工作日内无息退还。"),
        ("第四条 免租期", "免租期内乙方仅承担物业能耗费用，免租期不计入合同总额。"),
        ("第五条 违约责任", "任何一方违约，应赔偿守约方因此遭受的直接损失。"),
        ("第六条 争议解决", "因本合同产生的争议，双方应协商解决；协商不成的，提交标的物所在地人民法院管辖。"),
    ]
    for title, body in clauses:
        paragraph = document.add_paragraph()
        title_run = paragraph.add_run(title)
        title_run.bold = True
        paragraph.add_run("：" + body)

    document.add_paragraph()
    sign = add_table(document, ["甲方（盖章）", "乙方（盖章）"], [], widths=[8.5, 8.5])
    cells = sign.add_row().cells
    cells[0].text = "{{ party_a }}"
    cells[1].text = "{{ party_b }}"
    cells = sign.add_row().cells
    cells[0].text = "日期：{{ sign_date }}"
    cells[1].text = "日期：{{ sign_date }}"

    if revision_note:
        footer = document.add_paragraph()
        footer_run = footer.add_run(revision_note)
        footer_run.font.size = Pt(8)

    target = TEMPLATE_DIR / filename
    document.save(str(target))
    return target


def build_approval_record() -> Path:
    document = new_document("招商事项审批记录", "示例模板 · 虚构数据")
    add_kv_paragraph(document, "审批单号：", "{{ approval_no }}")
    add_kv_paragraph(document, "申请日期：", "{{ apply_date }}")
    add_kv_paragraph(document, "申请人：", "{{ applicant }}")
    add_kv_paragraph(document, "审批事项：", "{{ subject }}")
    add_kv_paragraph(document, "金额（元）：", "{{ amount_cents | money }}（大写：{{ amount_cents | rmb_upper }}）")
    document.add_paragraph()

    table = add_table(
        document,
        ["审批角色", "审批人", "结论", "时间"],
        [],
        widths=[4.5, 4.0, 3.0, 4.5],
    )
    add_loop_row_start(table, 4, "for row in approvals")
    cells = table.add_row().cells
    for index, expression in enumerate(
        ["{{ row.role }}", "{{ row.approver }}", "{{ row.decision }}", "{{ row.decided_at }}"]
    ):
        cells[index].text = ""
        cells[index].paragraphs[0].add_run(expression).font.size = Pt(9.5)
    add_loop_row_end(table, 4)

    document.add_paragraph()
    add_kv_paragraph(document, "审批结论：", "{{ conclusion }}")

    target = TEMPLATE_DIR / "approval_record_v1.docx"
    document.save(str(target))
    return target


def main() -> int:
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    built = [
        build_quote(),
        build_contract("contract_v1.docx"),
        build_contract("contract_v2_draft.docx", "本版本为起草稿，仅用于内部评审。"),
        build_approval_record(),
    ]
    for path in built:
        print(f"built {path.relative_to(PROJECT_ROOT)} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
