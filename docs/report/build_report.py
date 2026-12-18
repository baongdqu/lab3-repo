"""Build the Vietnamese NT548 Lab 03 Word report from the real evidence folder.

Run with a Python environment that has python-docx, e.g. the bundled runtime:
    python docs/report/build_report.py
All figures come from docs/evidence/ (screenshots, API snapshots, received email).
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs" / "evidence"
OUT = Path(__file__).with_name("NT548-Lab03-BaoCao.docx")

NAVY = "17365D"
BLUE = "1F5C99"
ACCENT = "2E75B6"
LIGHT_BLUE = "EAF2FB"
LIGHT_GRAY = "F3F5F7"
MID_GRAY = "D9E2F3"
TEXT_GRAY = "4B5563"
RED = "C0392B"
GREEN = "1E7B34"


# --------------------------------------------------------------------------- #
# Low-level helpers
# --------------------------------------------------------------------------- #

def set_east_asia(run, font_name: str) -> None:
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")


def shade_paragraph(paragraph, fill: str) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = p_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        p_pr.append(shd)
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")


def set_cell_margins(cell, top=70, bottom=70, left=95, right=95) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for edge, value in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        node = tc_mar.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def keep_row_together(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_paragraph_bottom_border(paragraph, color=ACCENT, size="18", space="4") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), space)
    bottom.set(qn("w:color"), color)
    pbdr.append(bottom)
    p_pr.append(pbdr)


def add_field(paragraph, field_name: str, font_size=8.5, color="6B7280") -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)
    run.font.name = "Calibri"
    run.font.size = Pt(font_size)
    run.font.color.rgb = RGBColor.from_string(color)


# --------------------------------------------------------------------------- #
# Document-level builders
# --------------------------------------------------------------------------- #

def setup_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.8)
    normal.font.color.rgb = RGBColor.from_string("1F2937")
    normal._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.12
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    heading_specs = {
        "Heading 1": (18, NAVY, 15, 8),
        "Heading 2": (13.2, BLUE, 11, 5),
        "Heading 3": (11.5, ACCENT, 8, 3),
    }
    for name, (size, color, before, after) in heading_specs.items():
        h = doc.styles[name]
        h.font.name = "Calibri"
        h.font.size = Pt(size)
        h.font.bold = True
        h.font.color.rgb = RGBColor.from_string(color)
        h._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Calibri")
        h.paragraph_format.space_before = Pt(before)
        h.paragraph_format.space_after = Pt(after)
        h.paragraph_format.keep_with_next = True
        h.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        h.paragraph_format.first_line_indent = Cm(0)

    for bullet_name in ("List Bullet", "List Number"):
        st = doc.styles[bullet_name]
        st.font.name = "Calibri"
        st.font.size = Pt(10.8)
        st.paragraph_format.space_after = Pt(3)
        st.paragraph_format.line_spacing = 1.12
        st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT


def setup_page(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.1)
    section.right_margin = Cm(1.8)
    section.top_margin = Cm(1.9)
    section.bottom_margin = Cm(1.8)
    section.header_distance = Cm(0.8)
    section.footer_distance = Cm(0.8)
    section.different_first_page_header_footer = True

    header = section.header.paragraphs[0]
    header.text = "NT548 · LAB 03  |  Giám sát microservices trên Kubernetes  |  Nhóm 1"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for run in header.runs:
        run.font.name = "Calibri"
        run.font.size = Pt(8.3)
        run.font.color.rgb = RGBColor.from_string("6B7280")
        run.font.italic = False
    set_paragraph_bottom_border(header, color="B8CCE4", size="6", space="3")

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = footer.add_run("Báo cáo thực hành NT548 — Lab 03  ·  Trang ")
    r.font.name = "Calibri"
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor.from_string("6B7280")
    add_field(footer, "PAGE")
    r = footer.add_run(" / ")
    r.font.name = "Calibri"
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor.from_string("6B7280")
    add_field(footer, "NUMPAGES")


def body(doc: Document, text: str, *, bold_prefix: str | None = None, indent=True, after=5, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(after)
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.75)
    if "**" in text:
        for idx, part in enumerate(text.split("**")):
            run = p.add_run(part)
            run.bold = idx % 2 == 1
    elif bold_prefix and text.startswith(bold_prefix):
        r = p.add_run(bold_prefix)
        r.bold = True
        p.add_run(text[len(bold_prefix):])
    else:
        p.add_run(text)
    return p


def bullets(doc: Document, items: list[str], *, style="List Bullet", after=3) -> None:
    for item in items:
        p = doc.add_paragraph(style=style)
        p.paragraph_format.space_after = Pt(after)
        if "**" in item:
            parts = item.split("**")
            for idx, part in enumerate(parts):
                run = p.add_run(part)
                run.bold = idx % 2 == 1
        else:
            p.add_run(item)


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths_cm: list[float],
              *, font_size=8.6, header_fill=NAVY, first_col_bold=False, align_center_cols=None,
              header_font_size=None, row_fills=None, keep_together=True):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.width = Cm(widths_cm[i])
        shade_cell(cell, header_fill)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(header)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(header_font_size or font_size + 0.3)
        r.font.color.rgb = RGBColor.from_string("FFFFFF")
        set_cell_margins(cell)
    set_repeat_table_header(table.rows[0])

    for ri, row in enumerate(rows):
        cells = table.add_row().cells
        if keep_together:
            keep_row_together(table.rows[-1])
        for ci, value in enumerate(row):
            cell = cells[ci]
            cell.width = Cm(widths_cm[ci])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if row_fills and ri < len(row_fills) and row_fills[ri]:
                shade_cell(cell, row_fills[ri])
            elif ri % 2 == 1:
                shade_cell(cell, "F7F9FC")
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if (align_center_cols and ci in align_center_cols) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(value))
            r.font.name = "Calibri"
            r.font.size = Pt(font_size)
            r.bold = first_col_bold and ci == 0
            if align_center_cols and ci in align_center_cols:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            set_cell_margins(cell)
    return table


def caption(doc: Document, text: str, *, before=False, keep_with_next=False, align=WD_ALIGN_PARAGRAPH.CENTER) -> None:
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(2 if before else 0)
    p.paragraph_format.space_after = Pt(3 if before else 9)
    p.paragraph_format.keep_with_next = keep_with_next
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(9)
    r.italic = True
    r.font.color.rgb = RGBColor.from_string("52606D")


def add_picture(doc: Document, filename: str, width_cm: float, cap: str) -> None:
    path = EVIDENCE / filename
    with Image.open(path) as image:
        w, h = image.size
        rgb = image.convert("RGB")
        # Screenshots were captured in a 1680x1100 browser viewport. Some pages
        # (Prometheus alerts, Alertmanager, email) leave a large uniform blank
        # area below the content. Trim only that bottom background for the
        # report; the untouched originals stay in docs/evidence/.
        background = rgb.getpixel((0, h - 1))
        last_content_row = 0
        for y in range(h - 1, -1, -1):
            differs = False
            for x in range(0, w, max(1, w // 100)):
                r, g, b = rgb.getpixel((x, y))
                if abs(r - background[0]) + abs(g - background[1]) + abs(b - background[2]) > 24:
                    differs = True
                    break
            if differs:
                last_content_row = y
                break
        display_path = path
        crop_note = ""
        if last_content_row and last_content_row < h - 40:
            report_images = Path(tempfile.gettempdir()) / "nt548-lab3-report-rendered"
            report_images.mkdir(parents=True, exist_ok=True)
            bottom = min(h, last_content_row + 28)
            display_path = report_images / filename
            rgb.crop((0, 0, w, bottom)).save(display_path)
            crop_note = f"; đã lược bỏ {h - bottom}px nền trống phía dưới khi trình bày"
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.keep_with_next = True
    run = p.add_run()
    run.add_picture(str(display_path), width=Cm(width_cm))
    # A thin light border on the screenshot paragraph is not needed; caption is
    # always immediately below and kept with the image.
    caption(doc, f"{cap}  (ảnh gốc {w}×{h}px trong docs/evidence/{filename}{crop_note})")


def code_block(doc: Document, text: str, *, label: str | None = None, font_size=7.9) -> None:
    if label:
        lp = doc.add_paragraph()
        lp.paragraph_format.space_after = Pt(1)
        lp.paragraph_format.space_before = Pt(2)
        lp.paragraph_format.keep_with_next = True
        lr = lp.add_run(label)
        lr.font.name = "Consolas"
        lr.font.size = Pt(8)
        lr.font.color.rgb = RGBColor.from_string(BLUE)
        lr.bold = True
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell = table.cell(0, 0)
    cell.width = Cm(17.0)
    shade_cell(cell, "F2F5F8")
    set_cell_margins(cell, top=75, bottom=75, left=120, right=100)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lines = text.strip("\n").split("\n")
    for i, line in enumerate(lines):
        if i:
            p.add_run().add_break()
        run = p.add_run(line if line else " ")
        run.font.name = "Consolas"
        run.font.size = Pt(font_size)
        set_east_asia(run, "Consolas")
        run.font.color.rgb = RGBColor.from_string("263238")
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(0)
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.line_spacing = 1.0
    for r in spacer.runs:
        r.font.size = Pt(2)
    spacer.add_run("").font.size = Pt(2)
    return table


def callout(doc: Document, title: str, text: str, *, fill=LIGHT_BLUE, title_color=NAVY) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell = table.cell(0, 0)
    cell.width = Cm(17.0)
    shade_cell(cell, fill)
    set_cell_margins(cell, top=95, bottom=95, left=140, right=140)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(title + "\n")
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(10.2)
    r.font.color.rgb = RGBColor.from_string(title_color)
    r2 = p.add_run(text)
    r2.font.name = "Calibri"
    r2.font.size = Pt(9.8)
    r2.font.color.rgb = RGBColor.from_string("1F2937")
    p.paragraph_format.line_spacing = 1.08
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT


# --------------------------------------------------------------------------- #
# Cover
# --------------------------------------------------------------------------- #

def add_cover(doc: Document) -> None:
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    banner.autofit = False
    c = banner.cell(0, 0)
    c.width = Cm(17.0)
    shade_cell(c, NAVY)
    set_cell_margins(c, top=130, bottom=130, left=140, right=140)
    p = c.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("TRƯỜNG ĐẠI HỌC CÔNG NGHỆ THÔNG TIN – ĐHQG-HCM\nKHOA MẠNG MÁY TÍNH VÀ TRUYỀN THÔNG")
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(11.5)
    r.font.color.rgb = RGBColor.from_string("FFFFFF")

    gap = doc.add_paragraph()
    gap.paragraph_format.space_before = Pt(34)
    gap.paragraph_format.space_after = Pt(0)
    gap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    gap.add_run("BÁO CÁO THỰC HÀNH").font.size = Pt(15)
    for r in gap.runs:
        r.font.name = "Calibri"
        r.font.color.rgb = RGBColor.from_string("6B7280")
        r.bold = True

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(6)
    title.paragraph_format.space_after = Pt(2)
    r = title.add_run("LAB 03")
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(46)
    r.font.color.rgb = RGBColor.from_string(NAVY)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_before = Pt(2)
    subtitle.paragraph_format.space_after = Pt(4)
    r = subtitle.add_run("XÂY DỰNG HỆ THỐNG GIÁM SÁT\nCHO ỨNG DỤNG MICROSERVICES TRÊN KUBERNETES\nVỚI PROMETHEUS, GRAFANA VÀ ALERTMANAGER")
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(16.2)
    r.font.color.rgb = RGBColor.from_string(BLUE)

    accent = doc.add_paragraph()
    accent.alignment = WD_ALIGN_PARAGRAPH.CENTER
    accent.paragraph_format.space_before = Pt(8)
    accent.paragraph_format.space_after = Pt(30)
    accent.add_run(" ").font.size = Pt(3)
    set_paragraph_bottom_border(accent, color=ACCENT, size="20", space="1")

    info = doc.add_table(rows=0, cols=2)
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    info.autofit = False
    for label, value in [
        ("Học phần", "Công nghệ DevOps và ứng dụng — NT548"),
        ("Lớp", "NT548.R11"),
        ("Giảng viên hướng dẫn", "ThS. Lê Anh Tuấn"),
        ("Nhóm thực hiện", "Nhóm 1"),
        ("Thời gian thực hiện", "Đêm 18–19 tháng 12 năm 2026"),
        ("Mã nguồn / minh chứng", "github.com/baongdqu/lab3-repo"),
    ]:
        row = info.add_row().cells
        row[0].width = Cm(5.0)
        row[1].width = Cm(12.0)
        for cell in row:
            set_cell_margins(cell, top=38, bottom=38, left=80, right=80)
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
        r = row[0].paragraphs[0].add_run(label)
        r.bold = True
        r.font.size = Pt(11)
        r.font.name = "Calibri"
        r.font.color.rgb = RGBColor.from_string(BLUE)
        r = row[1].paragraphs[0].add_run(value)
        r.font.size = Pt(11)
        r.font.name = "Calibri"
        r.font.color.rgb = RGBColor.from_string("1F2937")

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(25)
    spacer.paragraph_format.space_after = Pt(3)
    spacer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = spacer.add_run("THÀNH VIÊN THỰC HIỆN")
    r.bold = True
    r.font.size = Pt(11)
    r.font.name = "Calibri"
    r.font.color.rgb = RGBColor.from_string(NAVY)

    add_table(
        doc,
        ["STT", "Họ và tên", "MSSV", "GitHub"],
        [
            ["1", "Nguyễn Duy Quốc Bảo", "23520119", "@baongdqu"],
            ["2", "Nguyễn Hùng Cường", "23520201", "@NguyenHungCuongg"],
            ["3", "Cao Văn Tài", "22521269", "@gooderday1805"],
            ["4", "Hồ Minh Đạt", "23520246", "@senkochi"],
        ],
        [1.2, 6.2, 2.6, 7.0],
        font_size=10,
        align_center_cols={0, 2},
    )

    end = doc.add_paragraph()
    end.alignment = WD_ALIGN_PARAGRAPH.CENTER
    end.paragraph_format.space_before = Pt(32)
    r = end.add_run("Thành phố Hồ Chí Minh, tháng 12 năm 2026")
    r.italic = True
    r.font.name = "Calibri"
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor.from_string(TEXT_GRAY)

    gap2 = doc.add_paragraph()
    gap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = gap2.add_run("Báo cáo được biên soạn từ kết quả triển khai thực tế trên cluster minikube lab3-cluster.\n"
                     "Toàn bộ ảnh, phản hồi API, email nhận được và log kiểm chứng nằm trong thư mục docs/evidence/.")
    r.italic = True
    r.font.name = "Calibri"
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor.from_string("6B7280")


# --------------------------------------------------------------------------- #
# Main content
# --------------------------------------------------------------------------- #

def add_toc(doc: Document) -> None:
    doc.add_heading("Mục lục", level=1)
    body(doc, "Báo cáo được tổ chức bám sát năm yêu cầu thực hành. Phần tóm tắt đứng trước để người đọc "
              "nhanh chóng đối chiếu kết quả; mỗi chương sau đó trình bày mục tiêu, cấu hình, kết quả và "
              "minh chứng tương ứng. Các tệp gốc được nhắc trong từng chương nằm trong repo lab3-repo.", indent=False)
    rows = [
        ["Tóm tắt", "Kết quả năm yêu cầu, môi trường, phân công — tự đánh giá, khó khăn và đề xuất."],
        ["Chương 1", "Triển khai kube-prometheus-stack bằng Helm (câu 1)."],
        ["Chương 2", "cert-manager, ClusterIssuer tự ký và Ingress TLS trên Cilium (câu 2)."],
        ["Chương 3", "Ứng dụng microservices, ServiceMonitor và target UP (câu 3)."],
        ["Chương 4", "PrometheusRule, Alertmanager, Slack/Email và diễn tập Firing → Resolved (câu 4)."],
        ["Chương 5", "Hai dashboard Grafana tự xây dựng và nạp bằng ConfigMap (câu 5)."],
        ["Chương 6", "Tổng kết, khó khăn — bài học, hạn chế, hướng phát triển, tài liệu tham khảo."],
        ["Phụ lục", "Cấu trúc mã nguồn, lệnh tái lập, danh mục minh chứng."],
    ]
    caption(doc, "Bảng 0.1 — Bố cục báo cáo", before=True, keep_with_next=True)
    add_table(doc, ["Phần", "Nội dung chính"], rows, [2.7, 14.3], font_size=9.3, first_col_bold=True,
              row_fills=[LIGHT_BLUE, None, None, None, None, None, None, None])
    body(doc, "Quy ước trình bày: tên tệp in bằng kiểu máy tính là đường dẫn tương đối trong repo; hình chụp "
              "màn hình là ảnh gốc không qua chỉnh sửa (trừ phép hiển thị lại nội dung HTML của email thật đã "
              "nhận qua IMAP). Thời gian trong ảnh tracer dùng giờ Việt Nam (UTC+07:00); thời gian email lấy "
              "theo header UTC. Số liệu bảng được đối chiếu với docs/evidence/verify-output.txt.",
         indent=False, after=8)

    doc.add_heading("Kết quả cốt lõi trong một khung nhìn", level=2)
    callout(doc, "HOÀN THÀNH END-TO-END — 13/13 kiểm tra đạt, 25/25 test đạt",
            "• 4/4 target ứng dụng UP (api-gateway ×2, catalog-service, orders-service), metrics tại /metrics.\n"
            "• 3 Ingress HTTPS riêng cho Prometheus, Alertmanager, Grafana; certificate do cert-manager cấp; curl xác thực tin cậy HTTP 200.\n"
            "• 4 PrometheusRule tên riêng NT548Lab3*; đã gây lỗi thật thấy rule Firing, Alertmanager gửi Slack và Email, reset thấy RESOLVED.\n"
            "• 2 dashboard Grafana tự xây (4 và 5 panel), nạp hoàn toàn bằng ConfigMap; biến lọc namespace hoạt động.\n"
            "• Không có token Slack, mật khẩu SMTP hay khóa private nào được ghi vào repo.")
    code_block(doc,
               "Người dùng ──HTTPS──▶ Cilium Ingress (Envoy, 3 hostname .lab3.test)\n"
               "                         ├──▶ Prometheus  ◀── scrape 15s /metrics ── 4 app target\n"
               "                         ├──▶ Grafana ──PromQL──▶ Prometheus\n"
               "                         └──▶ Alertmanager\n"
               "PrometheusRule ──Firing/Resolved──▶ Alertmanager ──▶ Slack Incoming Webhook + Email SMTP TLS\n"
               "Grafana ◀── node-exporter + kube-state-metrics (CPU/RAM/Pod/Replica) ── Kubernetes 1.37",
               label="SƠ ĐỒ LUỒNG DỮ LIỆU ĐÃ KIỂM CHỨNG", font_size=8.1)


def add_summary(doc: Document) -> None:
    doc.add_heading("Tóm tắt", level=1)
    body(doc, "Đề tài yêu cầu xây dựng một hệ thống giám sát hoàn chỉnh cho ứng dụng microservices chạy trên "
              "Kubernetes, gồm lớp thu thập metrics, lớp lưu trữ và truy vấn Prometheus, lớp hiển thị Grafana "
              "và lớp phát cảnh báo Alertmanager. Nhóm 1 triển khai bài lab trên một cluster cục bộ bằng minikube "
              "để có thể kiểm chứng toàn bộ đường đi mà không phát sinh chi phí cloud, đồng thời vẫn sử dụng đầy "
              "đủ các thành phần và API sản xuất của hệ sinh thái Prometheus Operator.")
    body(doc, "Kết quả là ba microservice FastAPI (catalog-service, orders-service, api-gateway) được đóng gói "
              "image riêng, chạy trong namespace lab3-app với replica gateway 2 để minh họa nhiều target; "
              "mọi service đều xuất metrics HTTP (counter, histogram, app_info). Prometheus lấy metrics qua "
              "ServiceMonitor theo Service Discovery, đánh giá bốn cảnh báo tự viết và chuyển sự kiện tới "
              "Alertmanager. Alertmanager đã gửi thật một cảnh báo lỗi tới cả Slack và email, sau đó gửi thông "
              "báo khôi phục khi nhóm đưa hệ thống về trạng thái bình thường.")
    caption(doc, "Bảng 0.2 — Đối chiếu năm yêu cầu với kết quả và minh chứng", before=True, keep_with_next=True)
    add_table(doc, ["Yêu cầu", "Kết quả thực tế", "Minh chứng gốc"], [
        ["1. Helm kube-prometheus-stack", "Chart 96.7.0 (app v0.95.2), release kube-prometheus-stack revision 4, namespace monitoring. Prometheus v3.17.0, Alertmanager v0.35.1, Grafana v13.4.0, operator, kube-state-metrics, node-exporter đều sẵn sàng. Values không chứa secret; externalUrl trỏ hostname HTTPS lab.", "values yaml; helm list; verify-output.txt"],
        ["2. cert-manager + Ingress TLS Cilium", "cert-manager v1.22.0; ClusterIssuer lab3-selfsigned Ready. 3 Certificate Ready, SAN đúng 3 hostname, class cilium. GET qua HTTPS trả 200; curl --cacert báo ssl_verify_result=0.", "tls-https-verification.txt; certs/*.crt; các ảnh UI qua HTTPS"],
        ["3. ServiceMonitor — target UP", "ServiceMonitor lab3-app-monitor được chọn nhờ label release=kube-prometheus-stack. 4/4 target namespace lab3-app UP: api-gateway ×2, catalog-service, orders-service; metrics port http-metrics, scrape 15s.", "prometheus-targets-app-up.png; prometheus-app-targets.json"],
        ["4. Alert rules + Slack/Email", "4 rule tên NT548Lab3*, đủ expr/for/severity/annotations; rule error/latency loại request probe, AppDown dùng replicas_available của Deployment. Lỗi thật chuyển rule sang Firing (giá trị 5xx=100%, label namespace/job đầy đủ), Alertmanager gửi Slack + Email; reset chuyển Resolved. notifications_failed_total=0 cho cả hai integration.", "prometheus-alerts-firing.png; alertmanager-firing.png; email-firing/resolved.png + .eml; metrics txt; prometheus-rules-appdown-firing.json"],
        ["5. Grafana dashboards tự xây", "Namespace Overview 4 panel (CPU, RAM, số Pod, trạng thái Pod) + biến namespace multi/includeAll; Application Metrics 5 panel (request rate, 5xx, p95 latency, replica, status). Nạp qua 2 ConfigMap, không dùng dashboard mặc định của chart.", "grafana-*.png; dashboards/*.json; dashboards-configmaps.yaml"],
    ], [3.5, 9.2, 4.3], font_size=8.1, first_col_bold=True)

    doc.add_heading("Phạm vi, thời gian và môi trường", level=2)
    bullets(doc, [
        "**Phạm vi:** toàn bộ năm câu của bài thực hành Lab 03, triển khai thật trên Kubernetes, không dùng dữ liệu mô phỏng hay ảnh dựng. Ứng dụng lưu dữ liệu trong bộ nhớ — phù hợp mục tiêu lab là giám sát; không bao gồm cơ sở dữ liệu bền vững.",
        "**Thời gian thực hiện:** đêm 18–19/12/2026 (phiên rà soát và diễn tập cuối ngày 19/12 giờ Việt Nam). Địa điểm: môi trường Docker Desktop + minikube trên máy của nhóm. Báo cáo hoàn thiện ngay sau khi kiểm chứng và khôi phục trạng thái lành mạnh.",
        "**Cluster:** minikube v1.39, profile lab3-cluster, 1 node Docker driver, Kubernetes v1.37.0, 4 vCPU / 5120 MiB cấp cho node. Docker Engine 29.7.2. Node InternalIP 192.168.49.2.",
        "**Công cụ:** kubectl, Helm v3.22.2, Python 3.12.9 với FastAPI/Uvicorn/httpx/prometheus-client; pytest 8.3.5 + PyYAML 6.0.3 cho kiểm thử; Playwright + Chrome headless cho ảnh chụp giao diện qua HTTPS.",
        "**Nguyên tắc bảo mật và tái lập:** mọi cấu hình nằm trong file văn bản có thể review; secret thật chỉ tạo trong Kubernetes Secret bằng script không in giá trị; không có mật khẩu/token trong git; các bước cài đặt có script PowerShell idempotent và README.",
    ])

    doc.add_heading("Phân công công việc và tự đánh giá", level=2)
    caption(doc, "Bảng 0.3 — Phân công công việc của Nhóm 1", before=True, keep_with_next=True)
    add_table(doc, ["Thành viên", "Nhiệm vụ chính", "Sản phẩm bàn giao", "Tự đánh giá"], [
        ["Nguyễn Duy Quốc Bảo\n23520119 — Nhóm trưởng", "Thiết kế kiến trúc tổng thể; triển khai Cilium, cert-manager, kube-prometheus-stack; phát triển api-gateway; tích hợp và rà soát báo cáo.", "platform/*.yaml; apps/manifests; api-gateway; README; báo cáo", "Hoàn thành 100%"],
        ["Nguyễn Hùng Cường\n23520201", "Phát triển catalog-service; cấu hình ServiceMonitor; soạn bộ PrometheusRule và kịch bản sinh tải kiểm thử cảnh báo.", "catalog-service; servicemonitor-app.yaml; prometheus-rules.yaml; apps/scripts/load_test.py", "Hoàn thành 100%"],
        ["Cao Văn Tài\n22521269", "Phát triển orders-service; thiết kế dashboard JSON/ConfigMap; kiểm chứng Ingress HTTPS, certificate và giao diện Grafana.", "orders-service; monitoring/dashboards/*; dashboards-configmaps.yaml; ảnh kiểm chứng HTTPS", "Hoàn thành 100%"],
        ["Hồ Minh Đạt\n23520246", "Soạn template Alertmanager và script Secret; viết static test; thu thập minh chứng, kiểm tra bảo mật, đóng gói repo và Word.", "alertmanager.yaml.template; configure-alerting.ps1; tests/test_lab3_config.py; docs/evidence; báo cáo", "Hoàn thành 100%"],
    ], [3.0, 7.2, 4.8, 2.0], font_size=8.1, first_col_bold=True, align_center_cols={3})
    body(doc, "Nhóm thực hiện theo hình thức làm việc nhóm, kiểm tra chéo cấu hình và kết quả trên cùng một cluster. "
              "Bảng tự đánh giá phản ánh mức độ hoàn thành phần việc được giao; các thành viên đều tham gia đọc, "
              "kiểm chứng và thống nhất nội dung trước khi nộp. Khó khăn, bài học và kiến nghị được trình bày "
              "tóm tắt dưới đây và đầy đủ ở Chương 6.", indent=False)

    doc.add_heading("Khó khăn chính và đề xuất", level=2)
    bullets(doc, [
        "**Cilium Ingress phụ thuộc kube-proxy replacement.** Bản cài đầu tiên đặt kubeProxyReplacement=false nên Envoy không phục vụ Ingress. Nhóm nâng cấp release với kubeProxyReplacement=true, k8sServiceHost/k8sServicePort đúng Node IP:8443; sau đó cả ba hostname HTTPS hoạt động.",
        "**Cấu hình Alertmanager theo operator v0.95.** Trường alertmanagerConfiguration.name trỏ tới Custom Resource AlertmanagerConfig, không phải Secret thường. Nhóm chuyển sang alertmanagerSpec.configSecret trỏ Secret monitoring/lab3-alertmanager-config (key alertmanager.yaml), đồng thời sinh Secret bằng script để tránh ghi token vào values.",
        "**Thay đổi label cAdvisor trên Kubernetes 1.37.** Series CPU/RAM không còn label container; truy vấn cũ có điều kiện container!=\"\" trả rỗng. Dashboard chuyển sang lọc namespace=~\"$namespace\" và giữ cpu=\"total\" cho CPU; đã đối chiếu dữ liệu thực trước khi chốt.",
        "**Vận hành cục bộ.** Port-forward gắn với Pod nên đứt khi rollout FAIL_RATE; cần chạy lại. Grafana 13 có độ trễ vài giây khi nạp panel sau đăng nhập. Nhóm đã ghi nhận, chờ legend xuất hiện mới chụp và đưa các lưu ý vào README để tái lập.",
    ])
    body(doc, "**Kiến nghị:** (1) tiếp tục dùng quy trình values + Secret như hiện tại, chuyển sang External Secrets hoặc sealed-secrets khi triển khai thật; (2) bổ sung gateway Alertmanager hoặc dùng email group thay vì gửi tới một hộp thư cá nhân khi vận hành nhiều người; (3) đưa kịch bản inject FAIL_RATE, kiểm tra Firing/Resolved và pytest vào CI định kỳ để phát hiện hồi quy; (4) khi lên production, thay issuer self-signed bằng CA nội bộ/ACME và thêm lưu trữ bền vững cho Prometheus, Grafana.", indent=False)


def add_chapter1(doc: Document) -> None:
    heading = doc.add_heading("Chương 1. Triển khai kube-prometheus-stack bằng Helm", level=1)
    heading.paragraph_format.page_break_before = True
    doc.add_heading("1.1. Mục tiêu và kiến trúc thành phần", level=2)
    body(doc, "Câu 1 yêu cầu triển khai Prometheus, Alertmanager, Grafana, Node Exporter và kube-state-metrics vào "
              "namespace monitoring bằng Helm chart kube-prometheus-stack, đồng thời lưu cấu hình trong values "
              "không chứa token/mật khẩu và ghi rõ phiên bản chart. Nhóm dùng chart chính thức "
              "prometheus-community/kube-prometheus-stack phiên bản 96.7.0 (metadata ứng dụng v0.95.2). Release "
              "được cài với tên kube-prometheus-stack tại namespace monitoring; values đã review nằm tại "
              "monitoring/kube-prometheus-stack-values.yaml.")
    body(doc, "Chart cài theo mô hình Prometheus Operator: các CustomResource và controller sinh cấu hình "
              "declarative thay vì sửa thủ công prometheus.yml. Bảng dưới tóm tắt các workload thực tế sau khi cài.")
    caption(doc, "Bảng 1.1 — Các thành phần kube-prometheus-stack đã triển khai", before=True, keep_with_next=True)
    add_table(doc, ["Thành phần (workload thực tế)", "Vai trò trong hệ thống giám sát"], [
        ["kube-prometheus-stack-prometheus-0\nStatefulSet, 2/2 container", "Prometheus v3.17.0-distroless: thu thập (scrape) metrics qua ServiceMonitor/PodMonitor, lưu TSDB theo thời gian, đánh giá recording/alerting rule. Config reloader là container đi kèm."],
        ["kube-prometheus-stack-alertmanager-0\nStatefulSet, 2/2 container", "Alertmanager v0.35.1-distroless: nhận cảnh báo từ Prometheus, gom nhóm, chống trùng, gửi Slack/Email; cấu hình đọc từ Secret lab3-alertmanager-config."],
        ["kube-prometheus-stack-grafana\nDeployment, 3/3 container", "Grafana 13.4.0: trực quan hóa PromQL, datasource UID prometheus, nạp dashboard từ ConfigMap nhờ sidecar; admin lấy từ Secret lab3-grafana-admin."],
        ["kube-prometheus-stack-operator\nDeployment", "Prometheus Operator v0.95.2: quản lý CRD Prometheus/Alertmanager/ServiceMonitor/PrometheusRule, sinh cấu hình và điều phối Pod."],
        ["kube-prometheus-stack-kube-state-metrics\nDeployment", "Sinh metrics trạng thái đối tượng Kubernetes (Deployment, Pod, Replica…) — nguồn số liệu replica và pod phase cho dashboard."],
        ["kube-prometheus-stack-prometheus-node-exporter\nDaemonSet trên node", "Xuất metrics phần cứng/hệ điều hành của node (CPU, memory, network, disk) — nguồn rule NT548Lab3NodeCPUHigh và biểu đồ CPU/RAM."],
    ], [5.7, 11.3], font_size=8.5, first_col_bold=True)

    doc.add_heading("1.2. Cấu hình values đã review", level=2)
    body(doc, "Tệp values chỉ chứa tham chiếu cấu hình và tên Secret, tuyệt đối không chứa giá trị bí mật. Các "
              "lựa chọn chính được giải thích trong bảng dưới; những khóa không liệt kê giữ mặc định của chart "
              "hoặc được tinh chỉnh resource cho phù hợp máy 4 vCPU/5 GiB.")
    caption(doc, "Bảng 1.2 — Các khóa Helm values quan trọng", before=True, keep_with_next=True)
    add_table(doc, ["Khóa values", "Giá trị", "Lý do / hiệu quả"], [
        ["fullnameOverride", "kube-prometheus-stack", "Tên Service/Pod/CR ổn định, dễ tra cứu và khớp lệnh port-forward, dashboard."],
        ["crds.enabled", "true", "Cài CRD Prometheus Operator (ServiceMonitor, PrometheusRule, …) cùng chart."],
        ["defaultRules.create", "false", "Tắt bộ rule mặc định để chỉ còn 4 rule Lab 3 tự viết; tránh cảnh báo Watchdog/control-plane không liên quan trên minikube."],
        ["prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues", "true", "Prometheus chỉ chọn ServiceMonitor có label release: kube-prometheus-stack — khớp monitoring/servicemonitor-app.yaml."],
        ["prometheus.prometheusSpec.ruleSelectorNilUsesHelmValues", "true", "Tương tự cho PrometheusRule: rule phải có label release của Helm release."],
        ["retention / retentionSize / scrapeInterval / evaluationInterval", "2d / 2GB / 15s / 15s", "Vừa đủ dữ liệu cho dashboard 15 phút/lịch sử gần, tiết kiệm tài nguyên; evaluation 15s đủ nhạy cho demo alert."],
        ["alertmanager.enabled; alertmanagerSpec.replicas", "true; 1", "Bật Alertmanager một replica cho lab; retention 48h, resource request/limit nhỏ."],
        ["alertmanager.alertmanagerSpec.configSecret", "lab3-alertmanager-config", "Secret thường chứa alertmanager.yaml do script tạo; cấu hình thật chỉ nằm trong Secret."],
        ["grafana.enabled; defaultDashboardsEnabled", "true; false", "Bật Grafana nhưng không nạp dashboard mặc định của chart; chỉ dùng 2 dashboard tự xây từ ConfigMap."],
        ["grafana.admin.existingSecret + userKey/passwordKey", "lab3-grafana-admin; admin-user/admin-password", "Không đặt mật khẩu admin trong values; credential được tạo ngẫu nhiên vào Secret."],
        ["grafana.sidecar.dashboards.enabled, label, labelValue, searchNamespace", "true, grafana_dashboard, \"1\", monitoring", "Sidecar tự động import ConfigMap dán nhãn grafana_dashboard=1 đặt tại namespace monitoring."],
        ["kube-state-metrics.enabled; prometheus-node-exporter.enabled", "true; true", "Bảo đảm rõ ràng hai thành phần bắt buộc của đề bài được bật, dù giá trị mặc định của chart cũng bật."],
    ], [4.1, 4.9, 8.0], font_size=8.0, first_col_bold=True)

    body(doc, "Lệnh cài đặt/idempotent lặp lại được (đã chạy bằng Helm v3.22.2):", indent=False, after=2)
    code_block(doc,
        "helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update\n"
        "helm repo add jetstack https://charts.jetstack.io --force-update\n"
        "helm repo add cilium https://helm.cilium.io/ --force-update\n"
        "helm repo update\n"
        "helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack `\n"
        "  --version 96.7.0 --namespace monitoring `\n"
        "  -f monitoring/kube-prometheus-stack-values.yaml --wait --timeout 15m",
        label="CÀI KUBE-PROMETHEUS-STACK", font_size=8.0)

    doc.add_heading("1.3. Kết quả triển khai", level=2)
    body(doc, "Release ở trạng thái deployed; 6/6 Pod monitoring Running và Ready (StatefulSet Prometheus 2/2 "
              "container, Alertmanager 2/2, Grafana 3/3, ba Deployment còn lại 1/1). Các CRD do operator cài "
              "đặt đã phục vụ việc tạo ServiceMonitor, PrometheusRule và Certificate ở các câu sau. Lệnh "
              "helm list -A tại thời điểm chụp ghi nhận:")
    code_block(doc,
        "NAME                   NAMESPACE       REVISION  STATUS    CHART                          APP VERSION\n"
        "cert-manager           cert-manager    1         deployed  cert-manager-v1.22.0           v1.22.0\n"
        "cilium                 kube-system     2         deployed  cilium-1.20.6                  1.20.6\n"
        "kube-prometheus-stack  monitoring      3         deployed  kube-prometheus-stack-96.7.0   v0.95.2",
        label="HELM LIST -A (TRÍCH CÁC RELEASE LAB 3)", font_size=7.6)
    body(doc, "Kiểm chứng tự động trong docs/evidence/verify-output.txt ghi nhận các dòng PASS cho Helm release, "
              "Pod Ready và Grafana health (database=ok, version=13.4.0). Không có secret nào nằm trong "
              "values.yaml; Grafana admin password và cấu hình Alertmanager chỉ tồn tại trong Secret của cluster.")
    callout(doc, "BÀI HỌC CẦN NHỚ",
            "Với kube-prometheus-stack, việc chọn ServiceMonitor/PrometheusRule phụ thuộc label của object chứ không chỉ việc object tồn tại. "
            "Nhóm đã bật selectorNilUsesHelmValues và gắn đúng nhãn release: kube-prometheus-stack cho cả ServiceMonitor lẫn PrometheusRule. "
            "Ngoài ra, ở operator v0.95 cần phân biệt configSecret (Secret thường) với alertmanagerConfiguration.name (CR AlertmanagerConfig).")


def add_chapter2(doc: Document) -> None:
    heading = doc.add_heading("Chương 2. cert-manager và Cilium Ingress TLS", level=1)
    heading.paragraph_format.page_break_before = True
    doc.add_heading("2.1. Cài cert-manager và ClusterIssuer tự ký", level=2)
    body(doc, "Câu 2 yêu cầu cài cert-manager, tạo ClusterIssuer self-signed và tạo Ingress dùng ingress controller "
              "Cilium (ingressClassName: cilium) cho Prometheus, Alertmanager, Grafana qua HTTPS — mỗi giao diện "
              "một hostname. Nhóm dùng cert-manager phiên bản v1.22.0 với CRD được cài kèm (crds.enabled=true, "
              "keep=true) bằng platform/cert-manager-values.yaml. Sau khi controller sẵn sàng, nhóm áp dụng "
              "ClusterIssuer lab3-selfsigned.")
    code_block(doc,
        "apiVersion: cert-manager.io/v1\n"
        "kind: ClusterIssuer\n"
        "metadata:\n"
        "  name: lab3-selfsigned\n"
        "spec:\n"
        "  selfSigned: {}\n\n"
        "# Mỗi Ingress có annotation cert-manager.io/cluster-issuer: lab3-selfsigned.\n"
        "# cert-manager tạo Certificate + CertificateRequest + Secret TLS từ trường spec.tls.secretName.",
        label="CLUSTERISSUER TỰ KÝ (RÚT GỌN)", font_size=8.1)
    body(doc, "Issuer tự ký phát hành certificate ngay trong cluster, không phụ thuộc DNS công khai hay ACME. Ba "
              "Ingress tương ứng được đặt tại platform/ingress/; mỗi object có ingressClassName cilium, một rule "
              "hostname riêng, TLS secret riêng và annotation chỉ tới issuer lab3-selfsigned. Cấu trúc này bảo đảm "
              "mỗi giao diện có tên miền và certificate độc lập, dễ kiểm tra SAN.")
    caption(doc, "Bảng 2.1 — Ba Ingress hostname trỏ tới service monitoring", before=True, keep_with_next=True)
    add_table(doc, ["Hostname HTTPS", "Ingress / TLS secret", "Backend service:port"], [
        ["prometheus.lab3.test", "lab3-prometheus\nlab3-prometheus-tls", "kube-prometheus-stack-prometheus:9090"],
        ["alertmanager.lab3.test", "lab3-alertmanager\nlab3-alertmanager-tls", "kube-prometheus-stack-alertmanager:9093"],
        ["grafana.lab3.test", "lab3-grafana\nlab3-grafana-tls", "kube-prometheus-stack-grafana:80"],
    ], [5.0, 6.0, 6.0], font_size=8.8, first_col_bold=True)

    doc.add_heading("2.2. Cilium CNI và Envoy Ingress Controller", level=2)
    body(doc, "Minikube mới tạo không có ingress controller và cluster được khởi tạo với --cni=false để Cilium tự "
              "cài CNI. Cilium chart 1.20.6 được cài bằng platform/cilium-values.yaml với IPAM cluster-pool "
              "10.245.0.0/16 (mask 24), operator 1 replica; Hubble tắt để tiết kiệm tài nguyên. Các cấu hình "
              "quyết định cho Ingress được tóm tắt dưới đây. Lưu ý đây là điểm từng gây lỗi thực tế và đã sửa.")
    caption(doc, "Bảng 2.2 — Các khóa Cilium phục vụ CNI và Ingress", before=True, keep_with_next=True)
    add_table(doc, ["Khóa values", "Giá trị đã dùng", "Ý nghĩa"], [
        ["ipam.mode; operator.clusterPoolIPv4PodCIDRList; ...MaskSize", "cluster-pool; [10.245.0.0/16]; 24", "Dải IP Pod do Cilium cấp; Pod hiện tại nhận IP 10.245.x.y, hiển thị trong target labels và dashboard."],
        ["kubeProxyReplacement", "\"true\"", "Cilium Ingress Controller (Envoy) yêu cầu kube-proxy replacement được bật; bản đầu đặt false đã làm Envoy không phục vụ ingress."],
        ["k8sServiceHost; k8sServicePort", "192.168.49.2; \"8443\"", "API server reachable từ Cilium trên node Docker của minikube; phải khớp kết quả minikube ip -p lab3-cluster."],
        ["ingressController.enabled; default; loadbalancerMode", "true; false; shared", "Bật Envoy Ingress, không đặt làm default class, dùng chung một LoadBalancer service (shared) cho cả 3 Ingress."],
        ["ingressController.enforceHttps; service.name; service.type", "true; cilium-ingress; NodePort", "Ép HTTPS; dịch vụ vào là NodePort, nhóm tunnel bằng lệnh minikube service cilium-ingress -n kube-system --url khi thử từ Windows."],
        ["hubble.enabled; prometheus.enabled", "false; false", "Giảm tài nguyên cho lab; metrics giám sát do kube-prometheus-stack đảm nhiệm."],
    ], [5.3, 4.5, 7.2], font_size=8.1, first_col_bold=True)
    code_block(doc,
        "minikube start -p lab3-cluster --driver=docker --nodes=1 --cpus=4 --memory=5120mb `\n"
        "  --disk-size=30000mb --kubernetes-version=v1.37.0 --container-runtime=docker `\n"
        "  --cni=false --wait=all\n"
        "helm upgrade --install cilium cilium/cilium --version 1.20.6 --namespace kube-system `\n"
        "  -f platform/cilium-values.yaml --wait --timeout 15m\n"
        "kubectl config use-context lab3-cluster",
        label="TẠO CLUSTER VÀ CÀI CILIUM", font_size=7.9)

    doc.add_heading("2.3. Kết quả HTTPS và bằng chứng tin cậy certificate", level=2)
    body(doc, "Sau khi apply platform/ingress, cả ba Certificate chuyển READY=True; CertificateRequest tương ứng "
              "cũng Ready. Để chứng minh không chỉ là HTTP 200 mà còn xác thực chứng chỉ đúng hostname, nhóm xuất "
              "public certificate từ từng Secret TLS (chỉ tls.crt, không lấy tls.key), rồi gọi curl.exe với --cacert "
              "và --resolve tên host về 127.0.0.1:<cổng HTTPS> do tunnel minikube cung cấp. Kết quả thực tế:")
    code_block(doc,
        "[prometheus]   SubjectAltName=DNS Name=prometheus.lab3.test\n"
        "  Validity=2026-12-18 16:28:26 -> 2027-03-18 16:28:26\n"
        "  GET https://prometheus.lab3.test:<port>/-/ready  -> HTTP=200 ssl_verify_result=0\n"
        "  body: Prometheus Server is Ready.\n"
        "[alertmanager] SubjectAltName=DNS Name=alertmanager.lab3.test\n"
        "  GET https://alertmanager.lab3.test:<port>/-/ready -> HTTP=200 ssl_verify_result=0\n"
        "  body: OK\n"
        "[grafana]      SubjectAltName=DNS Name=grafana.lab3.test\n"
        "  GET https://grafana.lab3.test:<port>/api/health       -> HTTP=200 ssl_verify_result=0\n"
        "  body: {\"database\":\"ok\",\"version\":\"13.4.0\",...}",
        label="TRÍCH docs/evidence/tls-https-verification.txt (CỔNG THAY ĐỔI THEO TUNNEL)", font_size=7.9)
    caption(doc, "Bảng 2.3 — Certificate do cert-manager phát hành (public cert trong docs/evidence/certs/)", before=True, keep_with_next=True)
    add_table(doc, ["Secret TLS", "SAN", "Hiệu lực đến (giờ Việt Nam)", "Trạng thái"], [
        ["lab3-prometheus-tls", "prometheus.lab3.test", "2027-03-18 16:28:26", "Ready"],
        ["lab3-alertmanager-tls", "alertmanager.lab3.test", "2027-03-18 16:28:26", "Ready"],
        ["lab3-grafana-tls", "grafana.lab3.test", "2027-03-18 16:28:27", "Ready"],
    ], [4.6, 5.1, 4.7, 2.6], font_size=8.6, align_center_cols={2, 3})
    body(doc, "Cả ba kết quả đều có ssl_verify_result=0 — nghĩa là curl đã xác thực chuỗi tin cậy và tên host bằng "
              "chính certificate công khai do issuer tự ký phát hành, không dùng tùy chọn -k (insecure). Trong "
              "quá trình lab, nhóm cũng thấy yêu cầu HTTP tự chuyển hướng sang HTTPS (301) do ingressController.enforceHttps=true. "
              "Các ảnh giao diện Prometheus/Alertmanager/Grafana ở các chương sau được chụp qua chính các hostname "
              "HTTPS này bằng Playwright, với ignore_https_errors chỉ vì certificate self-signed chưa được hệ điều "
              "hành tin cậy; bằng chứng kiểm tra tin cậy ở trên là curl --cacert riêng.")
    callout(doc, "LƯU Ý VẬN HÀNH",
            "Certificate tự ký phù hợp môi trường lab và được tin cậy khi chỉ định --cacert. Không dùng issuer self-signed cho production; "
            "khi đó nên thay bằng CA nội bộ hoặc ACME. Các file trong docs/evidence/certs/ chỉ là public certificate (không có private key).")


def add_chapter3(doc: Document) -> None:
    heading = doc.add_heading("Chương 3. Ứng dụng microservices và ServiceMonitor", level=1)
    heading.paragraph_format.page_break_before = True
    doc.add_heading("3.1. Kiến trúc ứng dụng và instrumentation", level=2)
    body(doc, "Để có đối tượng giám sát thật, nhóm xây dựng ba service FastAPI độc lập, giao tiếp bằng HTTP nội "
              "bộ qua DNS Service của Kubernetes. api-gateway là điểm vào duy nhất cho client và có 2 replica để "
              "Prometheus thấy nhiều target cùng job; catalog-service và orders-service mỗi service 1 replica. "
              "Toàn bộ image là image local lab3/*:1.0.0, imagePullPolicy IfNotPresent và đã nạp vào minikube.")
    caption(doc, "Bảng 3.1 — Ba microservice trong namespace lab3-app", before=True, keep_with_next=True)
    add_table(doc, ["Service / replicas", "Vai trò và API chính", "Phụ thuộc nội bộ"], [
        ["catalog-service\n1 replica", "Danh mục sản phẩm trong bộ nhớ (4 sản phẩm mẫu). GET /products (tùy chọn category, q), GET /products/{id}; dùng để xác thực sản phẩm khi tạo đơn.", "Không có"],
        ["orders-service\n1 replica", "Đơn hàng trong bộ nhớ. GET /orders, POST /orders (Pydantic validate); trả 201 khi tạo; gọi catalog để kiểm tra product_id tồn tại.", "http://catalog-service:8000"],
        ["api-gateway\n2 replicas", "Cửa ngõ HTTP: GET /api/products, GET /api/products/{id}, GET/POST /api/orders; proxy request tới hai service sau. Cùng các endpoint vận hành /health, /ready, /metrics.", "CATALOG_URL, ORDERS_URL"],
    ], [3.7, 8.6, 4.7], font_size=8.6, first_col_bold=True)
    body(doc, "Mọi service đều có endpoint vận hành /health (liveness), /ready (readiness) và /metrics. Middleware "
              "metrics dùng prometheus_client với CollectorRegistry riêng cho từng tiến trình, ghi nhận cả method, "
              "route template và status code; /metrics được loại khỏi chính số request để tránh tự khuếch đại "
              "counter. Nhờ route template, các URL có tham số như /api/products/1 và /api/products/2 cùng góp "
              "vào một chuỗi có nhãn route ổn định, tránh bùng nổ cardinality. Bảng dưới là các metric ứng dụng "
              "đã quan sát được qua Prometheus.")
    caption(doc, "Bảng 3.2 — Metrics ứng dụng và ý nghĩa", before=True, keep_with_next=True)
    add_table(doc, ["Metric", "Loại", "Nhãn", "Dùng cho"], [
        ["http_requests_total", "Counter", "method, route, status", "Request rate, error rate 5xx, request rate theo status; nền cho rule NT548Lab3AppHighErrorRate."],
        ["http_request_duration_seconds_bucket / _sum / _count", "Histogram", "method, route, le (bucket)", "histogram_quantile(0.95, …) — p95 latency; nền cho rule NT548Lab3AppHighLatency."],
        ["app_info", "Info (gauge = 1)", "service, version", "Xác nhận phiên bản triển khai; bổ sung ngữ cảnh cho metric (emit dưới dạng app_info)."],
    ], [4.3, 2.2, 3.3, 7.1], font_size=8.4, first_col_bold=True)
    body(doc, "Ứng dụng có thêm hai biến môi trường phục vụ diễn tập có kiểm soát: FAIL_RATE (xác suất trả HTTP 500 "
              "cho endpoint nghiệp vụ, mặc định 0) và SLOW_MS (độ trễ cố ý, mặc định 0). Khi bật FAIL_RATE=1, "
              "gateway trả JSON lỗi có code INJECTED_FAILURE cho /api/* nhưng vẫn trả 200 cho /health, /ready và "
              "/metrics, nhờ đó Pod không bị restart và bài lab đo được lỗi tầng ứng dụng thực sự thay vì chỉ "
              "thấy target down. Đây là fault-injection của ứng dụng mẫu, được ghi rõ trong mã nguồn, không phải "
              "hành vi lỗi ngoài ý muốn. Mỗi response có X-Request-Id để đối chiếu log khi cần.")
    body(doc, "Các manifest triển khai dùng Kustomize (kubectl apply -k apps/manifests), mỗi Deployment có "
              "readinessProbe/livenessProbe, requests/limits CPU–RAM, securityContext non-root UID/GID 10001, "
              "readOnlyRootFilesystem, drop toàn bộ capability, seccomp RuntimeDefault và không automount token "
              "ServiceAccount. Service api-gateway có 2 port: http (80 → targetPort http) cho lưu thông người dùng "
              "và http-metrics (8000 → targetPort http) cho Prometheus. Cùng port container 8000 phục vụ cả API "
              "lẫn /metrics; việc đặt tên port trong Service là yêu cầu bắt buộc để ServiceMonitor tham chiếu theo tên.")

    doc.add_heading("3.2. ServiceMonitor — cộng đồng Prometheus tự phát hiện target ứng dụng", level=2)
    body(doc, "File monitoring/servicemonitor-app.yaml tạo ServiceMonitor lab3-app-monitor trong namespace "
              "monitoring, gắn label release: kube-prometheus-stack. Prometheus được cấu hình với "
              "serviceMonitorSelectorNilUsesHelmValues=true nên label này là điều kiện để object được chọn; "
              "nếu thiếu label, ServiceMonitor tồn tại nhưng Prometheus sẽ bỏ qua. jobLabel lấy giá trị label "
              "app.kubernetes.io/name của Service làm nhãn job, giúp đặt tên job là api-gateway, catalog-service, "
              "orders-service thay vì tên target dài.")
    code_block(doc,
        "apiVersion: monitoring.coreos.com/v1\n"
        "kind: ServiceMonitor\n"
        "metadata:\n"
        "  name: lab3-app-monitor\n"
        "  namespace: monitoring\n"
        "  labels:\n"
        "    release: kube-prometheus-stack\n"
        "spec:\n"
        "  jobLabel: app.kubernetes.io/name\n"
        "  selector:\n"
        "    matchLabels:\n"
        "      monitoring.lab3/scrape: \"true\"       # label trên cả 3 Service ứng dụng\n"
        "  namespaceSelector:\n"
        "    matchNames: [lab3-app]\n"
        "  endpoints:\n"
        "    - port: http-metrics                  # tên port trong Service\n"
        "      path: /metrics\n"
        "      scheme: http\n"
        "      interval: 15s\n"
        "      scrapeTimeout: 10s",
        label="TRÍCH monitoring/servicemonitor-app.yaml", font_size=7.9)
    body(doc, "Prometheus Operator theo dõi ServiceMonitor, sinh cấu hình scrape vào ConfigMap/Secret mà "
              "Prometheus đọc. Qua API Prometheus, nhóm thấy 4 active target với nhãn namespace=lab3-app, "
              "endpoint=http-metrics, container tương ứng và job lần lượt là orders-service, catalog-service, "
              "api-gateway (2 target). Cả bốn health=up, lastError rỗng. Đây là bằng chứng trực tiếp rằng "
              "ServiceMonitor được chọn và port đặt tên hoạt động đúng, không chỉ là suy luận từ việc object tồn tại.")
    add_picture(doc, "prometheus-targets-app-up.png", 16.4,
                "Hình 3.1 — Prometheus Target health: nhóm serviceMonitor/monitoring/lab3-app-monitor/0, 4/4 target UP, namespace lab3-app")

    doc.add_heading("3.3. Kiểm tra và kết quả", level=2)
    bullets(doc, [
        "**Prometheus API:** up{namespace=\"lab3-app\"} trả bốn series giá trị 1; scrape 15s; lastScrape trong ảnh là vài giây trước thời điểm chụp.",
        "**Liên kết dữ liệu:** cùng các target này xuất hiện trong panel request rate và error rate của dashboard ứng dụng (Chương 5), chứng tỏ metrics HTTP thực sự được scrape chứ không chỉ có target health.",
        "**Phạm vi namespace:** selector của ServiceMonitor giới hạn matchNames lab3-app; các workload monitoring/kube-system không bị thuộc nhóm ứng dụng. Rule mặc định của chart đã tắt nên không có cảnh báo nền lẫn vào; một số target control-plane mặc định của chart vẫn DOWN do minikube không expose metric port (etcd, scheduler, controller-manager) — ngoài phạm vi ứng dụng và đã ghi rõ trong README.",
    ])
    callout(doc, "KẾT LUẬN CÂU 3",
            "ServiceMonitor nằm đúng namespace, có label release được Prometheus chọn, selector khớp nhãn monitoring.lab3/scrape=true trên cả 3 Service, "
            "port http-metrics được đặt tên và path /metrics được scrape mỗi 15 giây. Kết quả cuối: 4/4 target ứng dụng UP.")


def add_chapter4(doc: Document) -> None:
    heading = doc.add_heading("Chương 4. PrometheusRule, Alertmanager và gửi cảnh báo Slack/Email", level=1)
    heading.paragraph_format.page_break_before = True
    doc.add_heading("4.1. Bốn PrometheusRule tự xây dựng", level=2)
    body(doc, "Câu 4 yêu cầu tối thiểu 3 PrometheusRule, tên riêng không trùng rule có sẵn của chart, ít nhất "
              "một rule cho ứng dụng; mỗi rule có expr, for, labels.severity, annotations.summary/description; "
              "Alertmanager gửi cảnh báo qua Slack và Email, credential trong Kubernetes Secret. Nhóm tạo "
              "PrometheusRule lab3-alert-rules trong namespace monitoring, label release: kube-prometheus-stack "
              "và app.kubernetes.io/part-of: nt548-lab3 để Prometheus chọn. Nhóm đặt tên tất cả theo tiền tố "
              "NT548Lab3, giữ bốn rule duy nhất vì defaultRules.create=false; bảng dưới là nội dung đã triển khai.")
    caption(doc, "Bảng 4.1 — Bốn alert rule đang được Prometheus đánh giá", before=True, keep_with_next=True)
    add_table(doc, ["Tên rule", "Điều kiện rút gọn (PromQL đầy đủ trong file)", "for", "Severity / mục đích"], [
        ["NT548Lab3AppDown", "max by (namespace, deployment) (kube_deployment_status_replicas_available{namespace=\"lab3-app\"} == 0) — Deployment không còn replica khả dụng, kể cả khi bị scale về 0 hoặc target biến mất.", "1m", "critical — phát hiện Deployment ứng dụng mất toàn bộ replica khả dụng."],
        ["NT548Lab3AppHighErrorRate", "sum by (namespace,job)(rate(http_requests_total{namespace=\"lab3-app\",status=~\"5..\",route!~\"/health|/ready\"}[2m])) / clamp_min(sum by (namespace,job)(rate(cùng bộ lọc route}[2m])),1e-9) > 0.05", "1m", "warning — tỷ lệ HTTP 5xx > 5% trên traffic nghiệp vụ trong 2 phút; không tính probe."],
        ["NT548Lab3AppHighLatency", "histogram_quantile(0.95, sum by (le,namespace,job)(rate(http_request_duration_seconds_bucket{namespace=\"lab3-app\",route!~\"/health|/ready\"}[3m]))) > 1", "2m", "warning — p95 latency > 1 giây trong 3 phút trên traffic nghiệp vụ."],
        ["NT548Lab3NodeCPUHigh", "(100 - avg by(instance)(rate(node_cpu_seconds_total{mode=\"idle\"}[5m]))*100) > 80", "2m", "warning — CPU node > 80% trong 5 phút."],
    ], [3.3, 7.1, 1.0, 5.6], font_size=8.1, first_col_bold=True)
    body(doc, "Rule error rate và latency loại các request /health, /ready khỏi cả tử số lẫn mẫu số/histogram vì "
              "probe 200 OK không phải traffic nghiệp vụ; nếu tính vào, probe định kỳ sẽ pha loãng tỷ lệ lỗi và có "
              "thể khiến cảnh báo không chạy khi traffic thật thấp. Các phép tổng hợp giữ lại namespace và job để "
              "Alertmanager gom nhóm, hiển thị và gửi thông báo đúng ngữ cảnh. Rule error rate dùng mẫu số "
              "clamp_min(..., 1e-9) để tránh chia cho 0 khi chưa có request, đồng thời bảo đảm 0 lỗi không sinh "
              "cảnh báo. Rule latency dùng histogram_quantile trên các bucket của histogram đã ghi ở middleware. "
              "Rule AppDown dựa vào kube_deployment_status_replicas_available của kube-state-metrics thay vì chỉ "
              "up == 0, vì khi Deployment bị scale về 0 chuỗi up biến mất và phép so sánh == 0 trả về rỗng; cách mới "
              "phát hiện được cả tình huống mất toàn bộ replica. Công thức CPU node lấy nghịch đảo thời gian idle để "
              "ra phần trăm bận. Mỗi rule có labels team: nt548-lab3, severity tương ứng, annotations.summary ngắn "
              "và description nêu ngưỡng cùng giá trị thực tế. Tất cả rule thuộc group nt548-lab3-app.rules, interval "
              "15s. Khi kiểm tra qua /api/v1/rules, đúng 4 rule NT548Lab3* xuất hiện, health=ok; thử scale "
              "catalog-service về 0 cho thấy NT548Lab3AppDown chuyển pending rồi firing với value=0, label "
              "deployment=catalog-service, namespace=lab3-app; scale lại 1 rule trở về inactive.")
    code_block(doc,
        "- alert: NT548Lab3AppHighErrorRate\n"
        "  expr: |\n"
        "    sum by (namespace, job) (\n"
        "      rate(http_requests_total{namespace=\"lab3-app\",status=~\"5..\",route!~\"/health|/ready\"}[2m])\n"
        "    )\n"
        "    /\n"
        "    clamp_min(\n"
        "      sum by (namespace, job) (\n"
        "        rate(http_requests_total{namespace=\"lab3-app\",route!~\"/health|/ready\"}[2m])\n"
        "      ),\n"
        "      1e-9\n"
        "    )\n"
        "    > 0.05\n"
        "  for: 1m\n"
        "  labels: {severity: warning, team: nt548-lab3}\n"
        "  annotations:\n"
        "    summary: \"Ứng dụng {{ $labels.job }} có tỷ lệ lỗi 5xx > 5%\"\n"
        "    description: \"Service {{ $labels.job }} có tỷ lệ response 5xx là {{ $value | humanizePercentage }} ...\"",
        label="RULE ĐƯỢC DÙNG TRONG DIỄN TẬP (TRÍCH)", font_size=7.8)

    doc.add_heading("4.2. Alertmanager: cấu hình route và hai kênh Slack + Email", level=2)
    body(doc, "Cấu hình Alertmanager không nằm trong values hay repo ở dạng đã điền giá trị thật. Repo chỉ có "
              "template monitoring/alertmanager/alertmanager.yaml.template với các placeholder; script "
              "scripts/configure-alerting.ps1 nhận credential từ biến môi trường LAB3_* hoặc nhập ẩn bằng "
              "Read-Host, render YAML, gọi kubectl tạo Secret lab3-alertmanager-config (khóa alertmanager.yaml) "
              "rồi rollout restart StatefulSet Alertmanager và chờ sẵn sàng. File tạm được xóa trong finally; "
              "script không in webhook, mật khẩu hay nội dung đã render. Nhờ vậy chỉ Secret trong cluster giữ "
              "các giá trị thật.")
    code_block(doc,
        "route:\n"
        "  receiver: \"null\"                    # mặc định không gửi các alert ngoài phạm vi lab\n"
        "  group_by: ['alertname', 'namespace', 'job']\n"
        "  group_wait: 10s\n"
        "  group_interval: 1m\n"
        "  repeat_interval: 4h\n"
        "  routes:\n"
        "    - matchers: [alertname =~ \"NT548Lab3.*\"]\n"
        "      receiver: lab3-slack-email\n"
        "      continue: false\n"
        "receivers:\n"
        "  - name: \"null\"\n"
        "  - name: lab3-slack-email\n"
        "    slack_configs:\n"
        "      - send_resolved: true\n"
        "        api_url: '__SLACK_WEBHOOK_URL__' # được thay bằng giá trị thật trong Secret\n"
        "        title: '[{{ .Status | toUpper }}] {{ .CommonLabels.alertname }} ({{ .CommonLabels.severity }})'\n"
        "    email_configs:\n"
        "      - send_resolved: true\n"
        "        to: '__EMAIL_TO__'\n"
        "        headers:\n"
        "          Subject: '[{{ .Status | toUpper }}] {{ .CommonLabels.alertname }} ({{ .CommonLabels.severity }})'\n"
        "global:\n"
        "  resolve_timeout: 5m\n"
        "  smtp_smarthost: 'smtp.gmail.com:587'\n"
        "  smtp_from / smtp_auth_username / smtp_auth_password: <từ Secret>  # không có trong repo\n"
        "  smtp_require_tls: true",
        label="TRÍCH TEMPLATE ĐÃ RENDER (GIÁ TRỊ THẬT KHÔNG BAO GIỜ IN RA)", font_size=7.4)
    bullets(doc, [
        "**Một nhóm nhận cả hai kênh:** receiver lab3-slack-email chứa đồng thời slack_configs (Incoming Webhook) và email_configs (SMTP TLS), đều bật send_resolved: true; cảnh báo Firing được gửi tới Slack và Email, khi khôi phục cũng gửi trạng thái Resolved.",
        "**Chỉ gửi cảnh báo Lab 3:** route gốc receiver null; con chỉ khớp alertname =~ NT548Lab3.* và continue false. Điều này tránh vô tình gửi Watchdog hay cảnh báo hạ tầng khác vào kênh của nhóm. Nhóm cũng tắt defaultRules của chart nên chỉ còn 4 cảnh báo tự viết.",
        "**Gom nhóm và chống ồn:** group_by alertname/namespace/job (các label đều có trên alert ứng dụng; rule node không có namespace/job nên chỉ gom theo alertname), group_wait 10s, group_interval 1m, repeat_interval 4h; inhibit critical→warning cùng alertname/namespace/job. Template Slack dùng {{ with .Labels.namespace }} để chỉ in dòng Namespace khi có, tránh dòng trống ở alert node. Cấu hình SMTP dùng smtp.gmail.com:587 kèm smtp_require_tls=true, xác thực bằng app password riêng (không dùng mật khẩu tài khoản chính); credential được cung cấp trực tiếp bởi nhóm và không nằm trong báo cáo/repo.",
    ])

    doc.add_heading("4.3. Diễn tập thực tế: Firing → gửi Slack/Email → Resolved", level=2)
    body(doc, "Nhóm không chỉ chứng minh rule có cú pháp đúng mà đã gây lỗi thật trên api-gateway rồi quan sát "
              "toàn bộ chuỗi. Kịch bản cuối được thực hiện lúc khoảng 00:09–00:19 ngày 19/12/2026 (giờ Việt Nam; "
              "tương ứng 17:09–17:19 UTC ngày 18/12/2026). "
              "Các bước: (1) giữ một port-forward tới svc/api-gateway; (2) đặt FAIL_RATE=1 cho Deployment và chờ "
              "rollout hai Pod mới; (3) chạy load_test.py 8 request/giây trong 360 giây tới các route nghiệp vụ; "
              "(4) theo dõi Prometheus rule, Alertmanager active alerts, email và Slack; (5) đặt FAIL_RATE=0, "
              "chờ rule inactive và Alertmanager gửi resolved.")
    code_block(doc,
        "kubectl -n lab3-app set env deployment/api-gateway FAIL_RATE=1\n"
        "kubectl -n lab3-app rollout status deployment/api-gateway --timeout=180s\n"
        "python apps/scripts/load_test.py --base-url http://127.0.0.1:18080 --duration 360 --rps 8 --interval 30\n"
        "# theo dõi trong lúc tải chạy:\n"
        "#   http://127.0.0.1:19090/api/v1/rules      -> NT548Lab3AppHighErrorRate = firing\n"
        "#   http://127.0.0.1:19093/api/v2/alerts    -> active, receiver lab3-slack-email\n"
        "kubectl -n lab3-app set env deployment/api-gateway FAIL_RATE=0\n"
        "kubectl -n lab3-app rollout status deployment/api-gateway --timeout=180s\n"
        "# chờ rule inactive, Alertmanager active alerts rỗng, kiểm tra email [RESOLVED]",
        label="TRÌNH TỰ DIỄN TẬP CUỐI (ĐÃ THỰC HIỆN)", font_size=7.8)
    body(doc, "Kịch bản sinh tải dùng httpx bất đồng bộ, gửi 8 request mỗi giây đều đặn và phân bổ luân phiên các "
              "route sản phẩm/đơn hàng; công cụ in thống kê mỗi 30 giây. Kết quả lần cuối: tổng 2.880 request, "
              "toàn bộ HTTP 500 (các nhóm lỗi gồm /api/orders, /api/products, /api/products/1, "
              "/api/products?category=keyboard). Vì các probe /health /ready vẫn 200 nên hai gateway Pod vẫn "
              "Ready, target up=1; cảnh báo phát từ ngữ nghĩa lỗi HTTP chứ không phải Pod bị restart. Rule error "
              "rate và latency đều lọc bỏ các route probe khỏi cả tử số và mẫu số/histogram. Vì vậy sau khi sửa, "
              "Prometheus ghi value=1 (100% lỗi) trên nhãn job=api-gateway, namespace=lab3-app; email Alertmanager "
              "gửi cũng ghi tỷ lệ 5xx 100% trên cửa sổ rate 2 phút, khớp hoàn toàn với dashboard. Trước khi sửa, "
              "probe 200 OK bị tính vào mẫu số làm alert chỉ báo 94,63% dù toàn bộ traffic nghiệp vụ lỗi; đó là "
              "lỗi ngữ nghĩa đã được khắc phục và được kiểm chứng lại bằng diễn tập này.")
    add_picture(doc, "prometheus-alerts-firing.png", 16.4,
                "Hình 4.1 — Prometheus Alerts: lọc NT548Lab3AppHighErrorRate, trạng thái FIRING (1); ba rule còn lại INACTIVE")
    add_picture(doc, "alertmanager-firing.png", 16.4,
                "Hình 4.2 — Alertmanager UI: alert NT548Lab3AppHighErrorRate active trong group receiver lab3-slack-email")
    add_picture(doc, "grafana-app-metrics-firing.png", 16.4,
                "Hình 4.3 — Grafana Application Metrics trong lúc lỗi: tỷ lệ HTTP 5xx 100%, request HTTP 500 tăng, p95 latency ở mức vài ms; replica vẫn available")
    body(doc, "Sau khi Alertmanager nhận alert đã firing, nó gửi thông báo theo đúng receiver. Bằng chứng định lượng "
              "được lấy trực tiếp từ endpoint /metrics của Alertmanager trong lúc alert active và sau khi resolved. "
              "Bộ đếm là luỹ kế trong vòng đời tiến trình Alertmanager hiện tại (đã khởi động lại khi nạp cấu hình "
              "mới); điều quan trọng là không có bất kỳ lỗi nào ở kênh nào và giá trị tiếp tục tăng sau lần "
              "firing/resolved này.")
    caption(doc, "Bảng 4.2 — Bộ đếm gửi thông báo của Alertmanager tại thời điểm alert đang Firing", before=True, keep_with_next=True)
    add_table(doc, ["Integration", "notifications_total", "notifications_failed_total (mọi reason)", "Ghi chú"], [
        ["slack", "1", "0", "Tiến trình Alertmanager mới ghi nhận 1 lần gửi thành công cho Firing; không lỗi."],
        ["email", "1", "0", "email_configs dùng SMTP TLS tới hộp thư đã khai báo; nội dung email thực nhận bên dưới."],
    ], [2.5, 4.0, 6.0, 4.5], font_size=8.6, align_center_cols={1, 2})
    body(doc, "Sau khi reset FAIL_RATE=0 và chờ đánh giá lại, cả hai integration đều tăng lên 2 và failures vẫn 0; "
              "rule trở lại inactive, active alerts của Alertmanager rỗng. Snapshot đầy đủ ở "
              "docs/evidence/alertmanager-delivery-metrics.txt và alertmanager-delivery-metrics-resolved.txt.")

    body(doc, "Email thực nhận có tiêu đề [FIRING] NT548Lab3AppHighErrorRate (warning) lúc 17:11:35 UTC ngày "
              "18/12/2026 (00:11:35 ngày 19/12 giờ Việt Nam), From/To đều là baongdqu@gmail.com (hộp thư nhóm "
              "dùng để kiểm chứng). Nhóm đọc lại "
              "hộp thư bằng IMAP với đúng app password đã cấp, lưu nguyên .eml, HTML đã decode và một bản JSON "
              "header/body; ảnh dưới là HTML thực của email được mở lại bằng trình duyệt headless để đưa vào báo cáo "
              "(không chỉnh sửa chữ). Nội dung thể hiện đầy đủ nhãn job=api-gateway, namespace=lab3-app, "
              "severity=warning, team=nt548-lab3; annotation description nêu tỷ lệ 5xx 100% trong 2 phút gần nhất "
              "(ngưỡng 5%). Các liên kết trong email đã dùng externalUrl https://alertmanager.lab3.test và "
              "https://prometheus.lab3.test thay cho DNS nội bộ ...monitoring:9093/9090; khi chạy local cần map "
              "hostname về 127.0.0.1 và cổng tunnel (hoặc reverse proxy 443) để mở liên kết.")
    add_picture(doc, "email-firing.png", 14.7,
                "Hình 4.4 — Email [FIRING] thực nhận từ Alertmanager; hiển thị lại từ HTML đã lưu trong docs/evidence/email-firing.html")
    caption(doc, "Bảng 4.3 — Hai email Alertmanager thực nhận trong lần diễn tập cuối", before=True, keep_with_next=True)
    add_table(doc, ["Trạng thái", "Thời gian gửi (UTC)", "Tiêu đề email", "Tệp gốc"], [
        ["Firing", "17:11:35 UTC — 18/12/2026", "[FIRING] NT548Lab3AppHighErrorRate (warning)", "email-firing.eml / .html / .json"],
        ["Resolved", "17:18:14 UTC — 18/12/2026", "[RESOLVED] NT548Lab3AppHighErrorRate (warning)", "email-resolved.eml / .html / .json"],
    ], [1.9, 3.5, 7.6, 4.0], font_size=8.5, align_center_cols={0, 1})
    body(doc, "Ảnh email Resolved và bằng chứng sau khôi phục được đặt ngay sau đây; nội dung chuyển sang [RESOLVED] "
              "và [1] Resolved, cùng danh sách nhãn như lúc firing. Việc email resolved thực sự đến hộp thư chứng minh "
              "send_resolved=true hoạt động chứ không chỉ gửi một lần lúc lỗi.")
    add_picture(doc, "email-resolved.png", 14.2,
                "Hình 4.5 — Email [RESOLVED] gửi khi hệ thống hồi phục; Alertmanager đã gửi thành công tới cả hai kênh")

    body(doc, "Về Slack, Incoming Webhook chỉ là kênh ghi một chiều, không có endpoint đọc lại lịch sử tin nhắn "
              "bằng webhook nên nhóm không thể chụp lại nội dung channel từ chính credential đó. Nhóm đã kiểm tra "
              "webhook độc lập trước khi diễn tập: HTTP POST JSON trả HTTP 200 body \"ok\"; trong lúc Alertmanager "
              "firing, các counter notifications_total{integration=\"slack\"}=1 và toàn bộ "
              "notifications_failed_total{integration=\"slack\",reason=...}=0; sau resolved tăng lên 2. Kết hợp "
              "phản hồi 200 ok và counter không lỗi cho thấy Alertmanager đã gửi thông báo tới Slack. Thành viên "
              "có quyền vào channel có thể mở trực tiếp để xem nội dung tin [FIRING]/[RESOLVED]. Báo cáo không "
              "tạo ảnh giả cho Slack; README cũng nêu rõ giới hạn minh chứng này.")
    callout(doc, "KẾT LUẬN CÂU 4",
            "Bốn PrometheusRule tên riêng, cấu hình đầy đủ và duy nhất, đã được Prometheus nạp health=ok. Gây lỗi HTTP 500 thật trên api-gateway qua tải 360 giây "
            "đã làm NT548Lab3AppHighErrorRate chuyển Firing, Alertmanager active alert với receiver lab3-slack-email, gửi thành công tới Slack và Email. "
            "Đặt FAIL_RATE=0 đưa rule về inactive và phát email [RESOLVED]; không có credential nào bị ghi vào repo.")


def add_chapter5(doc: Document) -> None:
    heading = doc.add_heading("Chương 5. Hai dashboard Grafana tự xây dựng và nạp bằng ConfigMap", level=1)
    heading.paragraph_format.page_break_before = True
    doc.add_heading("5.1. Mục tiêu, dữ liệu và cơ chế nạp dashboard", level=2)
    body(doc, "Câu 5 yêu cầu tự xây dựng dashboard Grafana (không dùng lại dashboard có sẵn của chart) hiển thị "
              "CPU, RAM, số lượng Pod và trạng thái Pod theo namespace, có biến lọc namespace; bổ sung dashboard "
              "riêng cho ứng dụng tối thiểu 4 panel request rate, error rate, latency, số replica; lưu cả hai "
              "dạng JSON và nạp vào Grafana qua ConfigMap. Nhóm tắt defaultDashboardsEnabled=false để Grafana "
              "không nạp dashboard mặc định. Hai JSON tự viết có UID duy nhất và schemaVersion 41, nằm tại "
              "monitoring/dashboards/namespace-overview.json và app-metrics.json. Tất cả panel dùng datasource "
              "UID cố định prometheus do Helm tạo; không dùng biến datasource khác.")
    body(doc, "Cơ chế provisioning: sidecar dashboard của Grafana được bật với label grafana_dashboard, labelValue "
              "\"1\", searchNamespace monitoring. monitoring/dashboards-configmaps.yaml chứa hai ConfigMap "
              "lab3-dashboard-namespace-overview và lab3-dashboard-app-metrics, mỗi object có label "
              "grafana_dashboard: \"1\", đặt trong namespace monitoring; data key chứa đúng nội dung JSON gốc. "
              "Sau khi kubectl apply, sidecar ghi file cấu hình cho Grafana; Grafana API xác nhận hai dashboard đã "
              "được provision và có đủ 4/5 panel. Test tĩnh kiểm tra JSON trong ConfigMap bằng byte với file gốc "
              "và nhãn sidecar; nếu sửa dashboard phải cập nhật cả hai nơi.")
    code_block(doc,
        "kubectl apply -f monitoring/dashboards-configmaps.yaml\n"
        "# ConfigMap (namespace monitoring):\n"
        "#   metadata.labels.grafana_dashboard: \"1\"\n"
        "#   data.'namespace-overview.json' = nội dung JSON dashboard 1\n"
        "#   data.'app-metrics.json'        = nội dung JSON dashboard 2\n"
        "# Grafana values: sidecar.dashboards.enabled=true, label=grafana_dashboard,\n"
        "#                  labelValue=\"1\", searchNamespace=monitoring; defaultDashboardsEnabled=false",
        label="NẠP DASHBOARD QUA CONFIGMAP", font_size=7.8)

    doc.add_heading("5.2. Dashboard 1 — NT548 Lab 3 - Namespace Overview", level=2)
    body(doc, "Dashboard cấp namespace gồm bốn panel, phù hợp yêu cầu về CPU, RAM, số Pod và trạng thái Pod. Biến "
              "template namespace kiểu query dùng label_values(kube_pod_info, namespace), bật multi=true, "
              "includeAll=true, allValue=\".*\", giá trị mặc định All. Mọi biểu thức panel đều dùng $namespace, vì "
              "vậy khi chọn một namespace cụ thể (ví dụ lab3-app) hoặc nhiều namespace, tất cả bốn panel lọc theo "
              "cùng lựa chọn. Bảng dưới ghi lại PromQL thực và đơn vị hiển thị.")
    caption(doc, "Bảng 5.1 — Bốn panel của dashboard Namespace Overview", before=True, keep_with_next=True)
    add_table(doc, ["Panel (vị trí)", "PromQL / dữ liệu", "Kiểu, đơn vị"], [
        ["CPU sử dụng theo Namespace", "sum by (namespace) (rate(container_cpu_usage_seconds_total{namespace=~\"$namespace\", cpu=\"total\"}[5m]))", "Time series — cores"],
        ["RAM working set theo Namespace", "sum by (namespace) (container_memory_working_set_bytes{namespace=~\"$namespace\"})", "Time series — bytes"],
        ["Số lượng Pod theo Namespace", "count by (namespace) (kube_pod_info{namespace=~\"$namespace\"})", "Stat — số nguyên"],
        ["Trạng thái Pod theo Namespace", "sum by (namespace, phase) (kube_pod_status_phase{namespace=~\"$namespace\", phase=~\"Running|Pending|Failed|Succeeded|Unknown\"} > 0)", "Time series — số Pod theo phase"],
    ], [4.1, 9.8, 3.1], font_size=7.8, first_col_bold=True)
    body(doc, "CPU hiển thị dạng cores; RAM theo byte được Grafana tự đổi sang MiB/GiB. Panel trạng thái dùng điều "
              "kiện > 0 để tránh vẽ các phase luôn bằng 0, đồng thời lọc đúng năm phase Kubernetes. Biểu thức dùng "
              "label namespace=~\"$namespace\" với All thành .*. Trên Kubernetes 1.37, các series cAdvisor không có "
              "nhãn container; nhóm đã truy vấn thực và phát hiện, từ đó bỏ điều kiện container!=\"\" thừa thay vì "
              "trình bày dashboard rỗng. Lựa chọn cpu=\"total\" vẫn giữ để tránh cộng trùng các chế độ CPU. Ảnh "
              "dưới là dashboard chụp lúc 17:54 ngày 18/12/2026, chọn All: 4 namespace xuất hiện (kube-system 10 "
              "Pod, monitoring 6, cert-manager 3, lab3-app 4); biểu đồ CPU/RAM và trạng thái đều có dữ liệu thực.")
    add_picture(doc, "grafana-namespace-overview.png", 16.4,
                "Hình 5.1 — Dashboard Namespace Overview do nhóm tự xây, biến Namespace = All; 4 panel có dữ liệu thực trên 4 namespace")

    doc.add_heading("5.3. Dashboard 2 — NT548 Lab 3 - Application Metrics", level=2)
    body(doc, "Dashboard ứng dụng có năm panel (vượt mức tối thiểu 4), tập trung vào sức khỏe HTTP của ba service "
              "trong lab3-app. Các panel bỏ qua route /health và /ready để request rate/latency phản ánh lưu "
              "lượng nghiệp vụ; lưu lượng probe không làm nhiễu cảnh báo. Panel replica lấy trạng thái từ "
              "kube-state-metrics, còn bốn panel còn lại lấy metrics do ứng dụng xuất và Prometheus scrape.")
    caption(doc, "Bảng 5.2 — Năm panel của dashboard Application Metrics", before=True, keep_with_next=True)
    add_table(doc, ["Panel", "Nguồn dữ liệu / PromQL chính", "Đơn vị"], [
        ["HTTP request rate theo service & route", "sum by (job, route) (rate(http_requests_total{namespace=\"lab3-app\", route!~\"/health|/ready\"}[2m]))", "req/s"],
        ["Tỷ lệ lỗi HTTP 5xx (%)", "100 * (tử số 5xx or 0*toàn bộ) / clamp_min(mẫu số, 1e-9) trên cửa sổ 2m; giữ 0% khi không có lỗi", "% — zero-preserving"],
        ["HTTP p95 latency theo service", "histogram_quantile(0.95, sum by (le, job) (rate(http_request_duration_seconds_bucket{namespace=\"lab3-app\", route!~\"/health|/ready\"}[3m])))", "giây"],
        ["Số lượng replica (available / desired)", "kube_deployment_status_replicas_available{namespace=\"lab3-app\"} và kube_deployment_spec_replicas{namespace=\"lab3-app\"}", "số replica"],
        ["Request rate theo mã HTTP status", "sum by (status) (rate(http_requests_total{namespace=\"lab3-app\", route!~\"/health|/ready\"}[2m]))", "req/s"],
    ], [4.4, 10.2, 2.4], font_size=7.8, first_col_bold=True)
    body(doc, "Công thức lỗi dùng toán tử or 0 * tổng để giữ chuỗi 0% ngay cả khi chưa có request 5xx, tránh "
              "khoảng trống dữ liệu trên biểu đồ. Mẫu số clamp_min 1e-9 tránh chia 0. Khoảng thời gian 2 phút cho "
              "request/error, 3 phút cho histogram p95 hòa hợp với các rule cảnh báo. Hình 5.2 là dashboard ở "
              "trạng thái lành mạnh sau khi kết thúc diễn tập, trong cửa sổ 5 phút gần nhất: không có 5xx, chỉ "
              "có HTTP 200/201, latency p95 ở mức mili-giây, replica api-gateway available=2 và hai service còn lại=1.")
    add_picture(doc, "grafana-app-metrics-normal.png", 16.4,
                "Hình 5.2 — Dashboard Application Metrics ở trạng thái bình thường: error rate 0%, request 200/201, p95 thấp, replica đủ")
    body(doc, "Hai dashboard đã được nạp thực tế và kiểm tra bằng API Grafana: mỗi object provisioned=true; "
              "Namespace Overview có 4 panel, Application Metrics có 5 panel. Test static test_lab3_config.py "
              "cũng xác nhận JSON hợp lệ, UID bắt đầu nt548-lab3-, có biến namespace, chuỗi truy vấn chứa "
              "container_cpu_usage_seconds_total, container_memory_working_set_bytes, kube_pod_info, "
              "kube_pod_status_phase, http_requests_total, http_request_duration_seconds_bucket và "
              "kube_deployment_status_replicas_available; ConfigMap chứa đúng nội dung JSON. Ảnh Hình 4.3 "
              "(Chương 4) cho thấy cùng dashboard Application Metrics phản ánh sự cố 100% 5xx khi bơm lỗi, "
              "chứng minh panel không phải dữ liệu tĩnh.")
    callout(doc, "KẾT LUẬN CÂU 5",
            "Hai dashboard được tự thiết kế hoàn toàn, không dùng dashboard mặc định của chart, lưu dạng JSON, nạp qua ConfigMap label grafana_dashboard=1. "
            "Dashboard namespace thỏa 4 chỉ tiêu và có biến lọc namespace áp dụng cho mọi panel; dashboard ứng dụng có 5 panel đáp ứng request rate, error rate, latency, replica "
            "và bổ sung request rate theo HTTP status.")


def add_conclusion(doc: Document) -> None:
    heading = doc.add_heading("Chương 6. Tổng kết, bài học và hướng phát triển", level=1)
    heading.paragraph_format.page_break_before = True
    doc.add_heading("6.1. Tổng kết kết quả", level=2)
    body(doc, "Nhóm đã hoàn thành cả năm yêu cầu của Lab 03 trên một cluster Kubernetes thật, với bằng chứng được "
              "thu từ hệ thống đang chạy. Hệ thống gồm lớp ứng dụng ba microservice có instrumentation đầy đủ; "
              "lớp thu thập và lưu trữ Prometheus lấy target tự động qua ServiceMonitor; lớp cảnh báo gồm bốn "
              "PrometheusRule tự xây và Alertmanager định tuyến tới cả Slack lẫn email; lớp hiển thị gồm hai "
              "dashboard Grafana tự xây nạp bằng ConfigMap; toàn bộ ba giao diện được xuất bản qua Cilium Ingress "
              "với certificate do cert-manager tự ký. Mọi service, deployment, rule, dashboard, script và tài liệu "
              "đều nằm trong repo lab3-repo và có thể tái lập bằng các bước README.")
    body(doc, "Kết quả kiểm chứng tự động cuối cùng: 13/13 PASS ở scripts/verify.ps1 (6 nhóm Pod Ready, 3 Certificate "
              "Ready, 4/4 app target UP, đúng 4 rule health=ok, 2 dashboard ConfigMap, Grafana health ok, 2 Secret "
              "tồn tại); 25/25 test đạt (14 unit test ứng dụng + 11 test tĩnh manifest/dashboard/template, gồm test "
              "unhandled exception được ghi thành HTTP 500 và test ngữ nghĩa PromQL/label/routing). Trạng "
              "thái cuối của cluster: FAIL_RATE=0, SLOW_MS=0, bốn alert rule inactive, Alertmanager không còn "
              "active alert, API gateway trả HTTP 200 cho /api/products. Cluster lab3-cluster được giữ chạy để "
              "người đọc có thể mở lại các giao diện; khi cần giải phóng tài nguyên, dùng scripts/cleanup.ps1 -Force.")

    doc.add_heading("6.2. Khó khăn thực tế và cách khắc phục", level=2)
    caption(doc, "Bảng 6.1 — Một số sự cố thực tế đã xử lý trong quá trình làm lab", before=True, keep_with_next=True)
    add_table(doc, ["Hiện tượng", "Nguyên nhân", "Cách khắc phục"], [
        ["Envoy không phục vụ Ingress; log yêu cầu kube-proxy-replacement; truy cập hostname không nhận kết nối.", "Lần cài Cilium đầu dùng kubeProxyReplacement=false, chưa khớp Ingress controller yêu cầu.", "Bật kubeProxyReplacement=\"true\", đặt k8sServiceHost=Node InternalIP 192.168.49.2 và k8sServicePort=8443; helm upgrade release Cilium tới revision 2; sau đó 3 hostname HTTPS trả 200."],
        ["Alertmanager lỗi khi cài lần đầu: không tìm thấy cấu hình/dò resource.", "operator v0.95 hiểu alertmanagerConfiguration.name là AlertmanagerConfig CR, không phải Secret thường.", "Dùng alertmanagerSpec.configSecret: lab3-alertmanager-config (Secret thường key alertmanager.yaml); render bằng script, restart StatefulSet và kiểm tra alertmanager_notifications_failed_total=0."],
        ["Panel CPU/RAM/số Pod trên dashboard namespace trống dù Prometheus UP.", "cAdvisor trên Kubernetes 1.37 không còn label container cho các series này; query có container!=\"\" trả rỗng.", "Truy vấn thực từng series, bỏ điều kiện label container thừa, giữ lọc namespace và cpu=\"total\"; đối chiếu kết quả trước khi chốt JSON."],
        ["Port-forward 18080/19093 báo connection refused sau khi set env/rollout.", "kubectl port-forward gắn với Pod cũ bị thay; listener cũ mất kết nối tới backend.", "Chạy lại port-forward sau mỗi rollout; trong script kiểm chứng, dùng Service proxy/kubectl get --raw để không phụ thuộc port-forward."],
        ["Panel Grafana trống vài giây ngay sau đăng nhập hoặc ngay sau khi đổi dashboard.", "Frontend Grafana 13 cần thời gian khởi tạo datasource/tải plugin và render; không phải lỗi Prometheus (log queryData status=ok).", "Chờ legend/dữ liệu xuất hiện rồi mới chụp ảnh; kiểm tra datasource health OK; không kết luận dashboard lỗi chỉ dựa ảnh chụp quá sớm."],
        ["Rà soát sau diễn tập: email báo 94,63% trong khi dashboard 100%; thông báo thiếu Namespace; link email trỏ DNS nội bộ; rule AppDown không thấy Deployment scale 0; exception chưa đếm; email/alert chưa có test ngữ nghĩa.", "Probe /health /ready 200 bị tính vào mẫu số rule; rule thiếu label namespace/job; chưa cấu hình externalUrl; AppDown chỉ dựa up==0; middleware không bọc call_next; test cũ chỉ kiểm cấu trúc.", "Lọc route probe ở tử/mẫu/histogram; giữ namespace/job; đổi group_by/inhibit/template sang job và in Namespace có điều kiện; đặt externalUrl HTTPS; AppDown dùng replicas_available (thử scale 0 thấy firing); bọc try/except/finally và thêm test; cập nhật tài liệu + diễn tập lại cho kết quả 100%."],
    ], [4.4, 5.4, 7.2], font_size=7.8, first_col_bold=True)

    doc.add_heading("6.3. Hạn chế và hướng phát triển", level=2)
    bullets(doc, [
        "**Phạm vi local:** toàn bộ chạy một node minikube, Prometheus/Alertmanager/Grafana đều một replica. Đây là môi trường học tập đủ để kiểm chứng chức năng nhưng chưa phải cấu hình HA; production nên chạy Alertmanager theo cụm, Prometheus HA/remote storage, backup Grafana.",
        "**Lưu trữ và dữ liệu ứng dụng:** Prometheus retention 2 ngày/2GB và có thể dùng volume tạm thời; catalog/orders lưu bộ nhớ nên mất khi Pod restart. Hướng phát triển: PVC cho Prometheus/Grafana, database thực cho orders/catalog, cấu hình sao lưu.",
        "**Bảo mật và vận hành:** certificate self-signed cần --cacert; Slack/SMTP app password đang được đưa qua biến môi trường/Secret. Production nên dùng issuer tin cậy/ACME, External Secrets hoặc Vault, xoay vòng secret, NetworkPolicy, RBAC tối thiểu, image scan (Trivy) và GitOps (Argo CD/Flux) có review.",
        "**Cảnh báo và quan sát:** bốn rule hiện là mức khởi đầu (error rate, latency, down, CPU). Có thể bổ sung SLO/error budget burn-rate, cảnh báo độ trễ p99, disk/memory, certificate expiry, pod restarts; dùng AlertmanagerConfig CR để quản lý route theo team thay vì Secret thủ công.",
        "**Tự động kiểm thử:** nhóm đã có unit/static test và script verify; bước tiếp theo là chạy định kỳ trong CI, thêm test end-to-end cho gửi cảnh báo bằng receiver thử (MailHog/mock Slack) và kiểm tra dashboard snapshot, tách khỏi môi trường thật.",
    ])

    doc.add_heading("6.4. Bài học và kiến nghị", level=2)
    body(doc, "Bài học lớn nhất là \"quan sát hệ thống quan sát\": một target UP hay một object tồn tại không đồng "
              "nghĩa dashboard có dữ liệu hay cảnh báo sẽ đến người nhận. Nhóm phải kiểm tra từng mắt xích bằng "
              "dữ liệu thật: Prometheus thấy target nào, query trả gì, rule ở trạng thái nào, Alertmanager route "
              "tới receiver nào, counter gửi thành công hay lỗi, email có thật sự đến hộp thư không. Việc ghi lại "
              "đầy đủ API snapshot, ảnh giao diện, email .eml và lý do từng lựa chọn cấu hình giúp phát hiện các "
              "lỗi \"âm thầm\" như label cAdvisor đổi, route rỗng hoặc dashboard trông rỗng.")
    body(doc, "Nhóm kiến nghị giữ các thực hành tốt đã áp dụng: values không chứa secret; mọi credential đi qua "
              "Secret/không in log; tên rule có tiền tố riêng và rule không trùng mặc định; ghi rõ known limitation "
              "trong README; và kết thúc mỗi diễn tập bằng khôi phục trạng thái bình thường, kiểm tra lại target, "
              "rule, alert và email resolved. Nếu mở rộng bài lab, nên thêm một bước gửi cảnh báo test tới "
              "receiver trung lập trong CI để không phụ thuộc tài khoản cá nhân của thành viên.")

    doc.add_heading("Tài liệu tham khảo", level=2)
    refs = [
        "Bộ môn Mạng máy tính — Trường Đại học Công nghệ Thông tin, NT548-BaiTapThucHanh-03.pdf: Bài tập thực hành 03, Công nghệ DevOps và ứng dụng.",
        "Prometheus Authors. Prometheus documentation — Alerting rules, Alertmanager configuration, PromQL. https://prometheus.io/docs/",
        "Prometheus Community. kube-prometheus-stack Helm chart (version 96.7.0). https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack",
        "cert-manager Authors. cert-manager documentation — SelfSigned Issuer, Ingress annotations. https://cert-manager.io/docs/",
        "Cilium Authors. Cilium Ingress Controller and kube-proxy replacement. https://docs.cilium.io/en/stable/network/servicemesh/ingress/",
        "Grafana Labs. Grafana documentation — Dashboard JSON model and provisioning via ConfigMap. https://grafana.com/docs/grafana/latest/administration/provisioning/",
        "FastAPI documentation; prometheus/client_python — instrumentation and metrics types. https://fastapi.tiangolo.com/ ; https://github.com/prometheus/client_python",
    ]
    for i, ref in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.7)
        p.paragraph_format.first_line_indent = Cm(-0.7)
        p.paragraph_format.space_after = Pt(3)
        p.add_run(f"[{i}] ").bold = True
        p.add_run(ref)


def add_appendix(doc: Document) -> None:
    heading = doc.add_heading("Phụ lục A. Cấu trúc mã nguồn và lệnh tái lập nhanh", level=1)
    heading.paragraph_format.page_break_before = True
    body(doc, "Repo lab3-repo chứa toàn bộ mã nguồn, manifest, cấu hình, test, script, minh chứng và báo cáo. "
              "Cấu trúc chính (rút gọn):", indent=False)
    code_block(doc,
        "lab3-repo/\n"
        "├── apps/\n"
        "│   ├── lab3common/metrics.py                # middleware, counter/histogram, FAIL_RATE/SLOW_MS, request id\n"
        "│   ├── services/{catalog-service,orders-service,api-gateway}/\n"
        "│   │   ├── app/main.py, tests/test_*.py, Dockerfile, requirements*.txt\n"
        "│   ├── manifests/                           # namespace + 3 Deployment/Service + kustomization\n"
        "│   └── scripts/load_test.py                 # sinh tải async httpx, rps cố định\n"
        "├── monitoring/\n"
        "│   ├── kube-prometheus-stack-values.yaml\n"
        "│   ├── servicemonitor-app.yaml, prometheus-rules.yaml\n"
        "│   ├── alertmanager/alertmanager.yaml.template, placeholder-config.yaml\n"
        "│   ├── dashboards/{namespace-overview,app-metrics}.json\n"
        "│   └── dashboards-configmaps.yaml\n"
        "├── platform/\n"
        "│   ├── cilium-values.yaml, cert-manager-values.yaml, cluster-issuer.yaml\n"
        "│   └── ingress/{prometheus,alertmanager,grafana}.yaml\n"
        "├── scripts/bootstrap.ps1, configure-alerting.ps1, verify.ps1, cleanup.ps1\n"
        "├── tests/test_lab3_config.py\n"
        "├── docs/evidence/                          # ảnh PNG, JSON API, email .eml/.html, verify-output.txt\n"
        "├── docs/report/NT548-Lab03-BaoCao.docx     # báo cáo này\n"
        "├── requirements-dev.txt\n"
        "└── README.md                                # hướng dẫn chi tiết, lưu ý vận hành",
        label="CÂY THƯ MỤC LAB3-REPO (RÚT GỌN)", font_size=7.5)
    doc.add_heading("A.1. Thứ tự lệnh chính", level=2)
    code_block(doc,
        "# Từ thư mục gốc lab3-repo, PowerShell (Docker Desktop đang chạy)\n"
        "powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1\n"
        "# -> tạo minikube lab3-cluster, cài Cilium/cert-manager/kube-prometheus-stack,\n"
        "#    build image, apply app + monitoring + ingress. Không xử lý secret thật.\n\n"
        "# Cung cấp credential thật trong biến môi trường phiên hiện tại rồi render Secret\n"
        "$env:LAB3_SLACK_WEBHOOK_URL=...; $env:LAB3_SMTP_HOST='smtp.gmail.com'; ...\n"
        "powershell -ExecutionPolicy Bypass -File scripts/configure-alerting.ps1\n"
        "Remove-Item Env:LAB3_SLACK_WEBHOOK_URL,Env:LAB3_SMTP_PASSWORD\n\n"
        "# Kiểm chứng và test\n"
        "powershell -ExecutionPolicy Bypass -File scripts/verify.ps1\n"
        "python -m pytest apps/services tests -q\n\n"
        "# Truy cập giao diện HTTPS (giữ cửa sổ tunnel mở)\n"
        "minikube -p lab3-cluster service cilium-ingress -n kube-system --url\n"
        "# hoặc port-forward không cần tunnel\n"
        "kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 19090:9090\n"
        "kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 13000:80\n"
        "kubectl -n monitoring port-forward svc/kube-prometheus-stack-alertmanager 19093:9093\n"
        "kubectl -n lab3-app port-forward svc/api-gateway 18080:80\n\n"
        "# Dọn dẹp khi hết nhu cầu\n"
        "powershell -ExecutionPolicy Bypass -File scripts/cleanup.ps1 -Force",
        label="CÁC LỆNH CHÍNH (CHI TIẾT VÀ BIẾN THỂ XEM README)", font_size=7.4)

    doc.add_heading("Phụ lục B. Danh mục minh chứng chính", level=1)
    body(doc, "Tất cả tệp dưới đây nằm trong docs/evidence/ của repo. Ảnh giao diện được chụp qua HTTPS bằng "
              "Playwright/Chrome headless; ảnh email được render lại từ HTML thật đã nhận. Không có giá trị "
              "credential hay private key trong thư mục này.", indent=False)
    caption(doc, "Bảng B.1 — Minh chứng theo yêu cầu", before=True, keep_with_next=True)
    add_table(doc, ["Nhóm / câu", "Tệp", "Nội dung"], [
        ["Kiểm chứng chung", "verify-output.txt", "Kết quả 13 PASS/0 FAIL của scripts/verify.ps1; Helm releases, Pod Ready, Certificate, Ingress, targets, rules, dashboard ConfigMap, Grafana health, Secret tồn tại."],
        ["Câu 2 — TLS", "tls-https-verification.txt; certs/*.crt", "SAN, issuer, hiệu lực certificate; curl --cacert trả HTTP 200 và ssl_verify_result=0 cho 3 hostname; chỉ public certificate."],
        ["Câu 3 — targets", "prometheus-targets-app-up.png; prometheus-app-targets.json", "Nhóm lab3-app-monitor 4/4 UP, nhãn namespace/service/job; nội dung activeTargets (rút gọn trường cần thiết)."],
        ["Câu 4 — rules", "prometheus-rules-firing.json; prometheus-alerts-firing.png; prometheus-rules-appdown-firing.json", "Cấu trúc rule, trạng thái firing của NT548Lab3AppHighErrorRate sau sửa (value=1, label namespace/job); snapshot AppDown firing khi scale catalog-service về 0; giao diện Prometheus đã lọc."],
        ["Câu 4 — Alertmanager", "alertmanager-firing.png; alertmanager-alerts-firing.json; alertmanager-delivery-metrics*.txt", "Active alert, receiver lab3-slack-email; bộ đếm notifications_total/failed_total của Slack/Email tại firing và sau resolved."],
        ["Câu 4 — minh chứng gửi thật", "email-firing.png, .eml, .html, .json; email-resolved.png, .eml, .html, .json", "Email [FIRING] nhận 17:11:35 UTC và [RESOLVED] nhận 17:18:14 UTC ngày 18/12/2026; nội dung HTML gốc thể hiện 100%, namespace/job, externalUrl HTTPS; không sửa nội dung."],
        ["Câu 5 — dashboard", "grafana-namespace-overview.png; grafana-app-metrics-normal.png; grafana-app-metrics-firing.png", "Dashboard namespace All + dashboard ứng dụng lúc bình thường và lúc lỗi; ảnh chụp sau khi dữ liệu panel đã render."],
        ["Cấu hình gốc", "monitoring/*.yaml, *.json; platform/*.yaml; apps/**", "Toàn bộ values (không secret), template Alertmanager, JSON dashboard, manifest, mã nguồn và test."],
    ], [3.2, 5.1, 8.7], font_size=7.8, first_col_bold=True)
    body(doc, "Ghi chú trung thực: Slack Incoming Webhook không có API đọc lại lịch sử bằng URL webhook; vì vậy "
              "minh chứng Slack trong repo gồm HTTP 200 ok khi kiểm tra kết nối, counter Alertmanager "
              "notifications_total{integration=\"slack\"} tăng và failures=0 — không có ảnh chụp channel do không "
              "thể đọc lại bằng credential đã cung cấp. Ngược lại, email có thể đọc qua IMAP nên nhóm lưu được "
              "toàn bộ email thật. README mục 8 ghi rõ giới hạn này; nhóm không dùng ảnh mô phỏng thay thế.",
         indent=False, after=4)
    body(doc, "— Hết báo cáo —", indent=False, align=WD_ALIGN_PARAGRAPH.CENTER, after=0)


def main() -> None:
    doc = Document()
    setup_styles(doc)
    setup_page(doc)
    props = doc.core_properties
    props.title = "NT548 Lab 03 — Báo cáo thực hành hệ thống giám sát microservices"
    props.subject = "Prometheus, Grafana, Alertmanager, ServiceMonitor, Cilium Ingress TLS"
    props.author = "Nhóm 1 — NT548.R11"
    props.keywords = "NT548, Lab 03, Kubernetes, Prometheus, Grafana, Alertmanager, Cilium, cert-manager"
    props.comments = "Báo cáo được tạo từ minh chứng thực tế trong docs/evidence/ ngày 19/12/2026."

    add_cover(doc)
    doc.add_page_break()
    add_toc(doc)
    doc.add_page_break()
    add_summary(doc)
    add_chapter1(doc)
    add_chapter2(doc)
    add_chapter3(doc)
    add_chapter4(doc)
    add_chapter5(doc)
    add_conclusion(doc)
    add_appendix(doc)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"Saved {OUT} ({OUT.stat().st_size} bytes)")
    print(f"Paragraphs: {len(doc.paragraphs)}, tables: {len(doc.tables)}, sections: {len(doc.sections)}")


if __name__ == "__main__":
    main()
