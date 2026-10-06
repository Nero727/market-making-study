"""task7_paper_docx.py -- write the task-7 paper (summary/TASK7_PAPER.md) as a Word document.

Presentation only: a small, purpose-built Markdown-to-Word converter for the constructs the paper uses
(title, section headings, paragraphs with **bold** / *italic* / `code`, whole-italic captions, indented
formula blocks, pipe tables with alignment, bullet and numbered lists, and figure images). The text is
copied verbatim; nothing is recomputed. Requires python-docx (presentation dependency only).

usage (from the task folder): python code/presentation/task7_paper_docx.py summary/TASK7_PAPER.md summary/TASK7_PAPER.docx
"""
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BODY_FONT, MONO_FONT = "Calibri", "Consolas"
INK, HEAD_INK, MUTED = RGBColor(0x1A, 0x1A, 0x1A), RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x55, 0x55, 0x55)
TOKEN = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)")


# --------------------------------------------------------------------------- styles and page
def setup(doc):
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)          # A4
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Cm(2.4))
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.2)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size, normal.font.color.rgb = BODY_FONT, Pt(10.5), INK
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.12
    for name, size, before in (("Title", 17, 0), ("Heading 1", 13, 14), ("Heading 2", 11.5, 10)):
        st = doc.styles[name]
        st.font.name, st.font.size, st.font.bold, st.font.color.rgb = BODY_FONT, Pt(size), True, HEAD_INK
        st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
        st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(before), Pt(4)
        st.paragraph_format.keep_with_next = True
    doc.styles["Title"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    footer = sec.footer.paragraphs[0]                                # centred page number
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run()
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = text
        run._r.append(el)
    run.font.size, run.font.color.rgb = Pt(9), MUTED


# --------------------------------------------------------------------------- inline text
def add_inline(par, text, italic=False, size=None, color=None):
    """Append text with **bold**, *italic* and `code` spans to a paragraph."""
    for part in TOKEN.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = par.add_run(part[2:-2]); run.bold = True; run.italic = italic
        elif part.startswith("`") and part.endswith("`"):
            run = par.add_run(part[1:-1]); run.font.name = MONO_FONT; run.italic = italic
            run._element.rPr.rFonts.set(qn("w:eastAsia"), MONO_FONT)
            run.font.size = Pt((size or 10.5) - 1)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            run = par.add_run(part[1:-1]); run.italic = not italic
        else:
            run = par.add_run(part); run.italic = italic
        if size:
            run.font.size = Pt(size) if not run.font.name == MONO_FONT else run.font.size
        if color is not None:
            run.font.color.rgb = color


def whole_italic(line):
    return line.startswith("*") and line.endswith("*") and not line.startswith("**")


# --------------------------------------------------------------------------- tables
def shade(cell, hex_fill):
    tc_pr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def add_table(doc, rows, width_cm):
    def cells(line):
        return [c.strip() for c in line.strip().strip("|").split("|")]
    header, sep, body = cells(rows[0]), cells(rows[1]), [cells(r) for r in rows[2:]]
    align = [WD_ALIGN_PARAGRAPH.RIGHT if s.endswith(":") and not s.startswith(":") else
             WD_ALIGN_PARAGRAPH.CENTER if s.startswith(":") and s.endswith(":") else WD_ALIGN_PARAGRAPH.LEFT for s in sep]
    has_header = any(header)
    data = ([header] if has_header else []) + body
    ncol = len(sep)
    table = doc.add_table(rows=len(data), cols=ncol)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    # column widths: share the page width in proportion to the longest text in each column
    longest = [max(len(r[c]) if c < len(r) else 0 for r in data) or 1 for c in range(ncol)]
    weights = [min(max(x, 6), 60) for x in longest]
    widths = [Cm(width_cm * w / sum(weights)) for w in weights]
    for ri, row in enumerate(data):
        for ci in range(ncol):
            cell = table.cell(ri, ci)
            cell.width = widths[ci]
            par = cell.paragraphs[0]
            par.paragraph_format.space_after = Pt(0)
            par.alignment = align[ci] if ci < len(align) else WD_ALIGN_PARAGRAPH.LEFT
            text = row[ci] if ci < len(row) else ""
            add_inline(par, text, size=9)
            if has_header and ri == 0:
                for run in par.runs:
                    run.bold = True
                shade(cell, "E8EDF3")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


# --------------------------------------------------------------------------- document
def convert(md_path, out_path):
    md_path, out_path = Path(md_path), Path(out_path)
    lines = md_path.read_text(encoding="utf-8").split("\n")
    doc = Document()
    setup(doc)
    page_text_width = 21.0 - 2 * 2.4
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1; continue
        if line.startswith("# "):
            doc.add_paragraph(line[2:].strip(), style="Title")
        elif line.startswith("## "):
            doc.add_heading(line[3:].strip(), level=1)
        elif line.startswith("### "):
            doc.add_heading(line[4:].strip(), level=2)
        elif line.startswith("![") and "](" in line:                      # figure
            src = line[line.index("](") + 2:line.rindex(")")]
            par = doc.add_paragraph(); par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            par.add_run().add_picture(str(md_path.parent / src), width=Cm(page_text_width - 0.4))
        elif line.startswith("|"):                                         # table
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i]); i += 1
            add_table(doc, block, page_text_width)
            continue
        elif line.startswith("    "):                                      # formula block
            while i < len(lines) and lines[i].startswith("    "):
                par = doc.add_paragraph(); par.paragraph_format.left_indent = Cm(1.0)
                par.paragraph_format.space_after = Pt(0)
                run = par.add_run(lines[i][4:]); run.font.name = MONO_FONT; run.font.size = Pt(9.5)
                run._element.rPr.rFonts.set(qn("w:eastAsia"), MONO_FONT)
                i += 1
            doc.paragraphs[-1].paragraph_format.space_after = Pt(6)
            continue
        elif line.startswith("- "):                                        # bullet list
            par = doc.add_paragraph(style="List Bullet"); par.paragraph_format.space_after = Pt(3)
            add_inline(par, line[2:].strip())
        elif re.match(r"^\d+\. ", line):                                   # numbered list (literal numbers)
            num, text = line.split(". ", 1)
            par = doc.add_paragraph(); fmt = par.paragraph_format
            fmt.left_indent, fmt.first_line_indent, fmt.space_after = Cm(0.8), Cm(-0.6), Pt(3)
            par.add_run(f"{num}.\t")
            fmt.tab_stops.add_tab_stop(Cm(0.8))
            add_inline(par, text.strip())
        elif whole_italic(line.strip()):                                   # byline / captions
            par = doc.add_paragraph()
            is_caption = line.strip()[1:].startswith(("Table", "Figure"))
            add_inline(par, line.strip()[1:-1], italic=True, size=9.5 if is_caption else 10, color=MUTED if not is_caption else None)
            if is_caption:
                par.paragraph_format.keep_with_next = True
        else:                                                              # paragraph (may span lines)
            text = [line.strip()]
            while i + 1 < len(lines) and lines[i + 1].strip() and not lines[i + 1].startswith(("#", "|", "- ", "![", "    ")) \
                    and not re.match(r"^\d+\. ", lines[i + 1]):
                i += 1; text.append(lines[i].strip())
            par = doc.add_paragraph()
            add_inline(par, " ".join(text))
        i += 1
    doc.core_properties.title = "Do Quotes Follow Trades? Glosten–Milgrom on Polymarket's 15-Minute Bitcoin Markets"
    doc.core_properties.subject = "Quant Market Making Study, task 7"
    doc.save(out_path)
    print("wrote", out_path)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2])
