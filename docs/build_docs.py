"""Génère les documents Word à partir des sources Markdown de docs/src/.

Usage : python docs/build_docs.py
- docs/src/fonctionnelle.md -> docs/Documentation_fonctionnelle.docx
- docs/src/technique.md     -> docs/Documentation_technique.docx
Le journal des modifications (docs/src/journal_modifications.md) est ajouté à la fin des deux.

Markdown pris en charge : titres #/##/###, paragraphes, **gras**, `code`, listes - et 1.,
citations >, tableaux |, blocs de code ```, images ![légende](chemin relatif à docs/).
"""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DOCS = Path(__file__).resolve().parent
SRC = DOCS / "src"
FONT = "Calibri"
ACCENT = RGBColor(0x1F, 0x4E, 0x79)
OUTPUTS = {
    "fonctionnelle.md": "Documentation_fonctionnelle.docx",
    "technique.md": "Documentation_technique.docx",
}


# ---------- utilitaires OXML ----------
def add_field(paragraph, instruction: str, placeholder: str = "") -> None:
    """Insère un champ Word (sommaire, numéro de page…)."""
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    begin.set(qn("w:dirty"), "true")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for el in (begin, instr, sep, text, end):
        run._r.append(el)


def shade(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def left_border(paragraph, color: str = "1F4E79") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    for k, v in {"w:val": "single", "w:sz": "18", "w:space": "8", "w:color": color}.items():
        left.set(qn(k), v)
    borders.append(left)
    p_pr.append(borders)


def restart_numbering(doc, paragraph) -> None:
    """Fait repartir une liste numérotée à 1 (nouvelle instance de numérotation)."""
    numbering = doc.part.numbering_part.numbering_definitions._numbering
    style_num_id = doc.styles["List Number"].element.pPr.numPr.numId.val
    abstract_id = numbering.num_having_numId(style_num_id).abstractNumId.val
    num = numbering.add_num(abstract_id)
    override = OxmlElement("w:lvlOverride")
    override.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:startOverride")
    start.set(qn("w:val"), "1")
    override.append(start)
    num.append(override)
    p_pr = paragraph._p.get_or_add_pPr()
    num_pr = p_pr.get_or_add_numPr()
    num_pr.get_or_add_ilvl().val = 0
    num_pr.get_or_add_numId().val = num.numId


def update_fields_on_open(doc) -> None:
    settings = doc.settings.element
    el = OxmlElement("w:updateFields")
    el.set(qn("w:val"), "true")
    settings.append(el)


# ---------- styles ----------
def setup_styles(doc) -> None:
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    for name, size, before, after in [
        ("Heading 1", 18, 18, 8),
        ("Heading 2", 14, 14, 6),
        ("Heading 3", 12, 10, 4),
    ]:
        st = styles[name]
        st.font.name = FONT
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = ACCENT
        st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.keep_with_next = True


# ---------- texte enrichi ----------
INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def add_inline(paragraph, text: str, bold: bool = False) -> None:
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0x6E, 0x40, 0x9A)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            run = paragraph.add_run(part[1:-1])
            run.italic = True
        else:
            run = paragraph.add_run(part)
        if bold:
            run.bold = True


# ---------- blocs ----------
def add_table(doc, rows: list[list[str]]) -> None:
    header, body = rows[0], rows[1:]
    ncols = len(header)
    table = doc.add_table(rows=1 + len(body), cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, line in enumerate([header, *body]):
        for j in range(ncols):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_inline(p, line[j] if j < len(line) else "", bold=(i == 0))
            for run in p.runs:
                run.font.size = Pt(9.5)
                if i == 0:
                    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            if i == 0:
                shade(cell, "1F4E79")
            elif i % 2 == 0:
                shade(cell, "EEF3F8")
    doc.add_paragraph()


def add_code(doc, lines: list[str]) -> None:
    for k, line in enumerate(lines):
        p = doc.add_paragraph()
        fmt = p.paragraph_format
        fmt.space_after = Pt(0)
        fmt.space_before = Pt(0)
        fmt.line_spacing = 1.0
        fmt.left_indent = Cm(0.4)
        if k == len(lines) - 1:
            fmt.space_after = Pt(8)
        run = p.add_run(line if line else " ")
        run.font.name = "Consolas"
        run.font.size = Pt(8.5)
        p_pr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:fill"), "F3F4F6")
        p_pr.append(shd)


def add_image(doc, caption: str, rel_path: str, base: Path) -> None:
    path = (base / rel_path).resolve()
    if not path.exists():
        p = doc.add_paragraph()
        add_inline(p, f"*[Image non disponible : {rel_path} — lancer le backtest puis régénérer]*")
        return
    doc.add_picture(str(path), width=Cm(15))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = cap.add_run(caption)
    run.italic = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x57, 0x60, 0x6A)


def parse_front_matter(text: str) -> tuple[dict, str]:
    meta: dict = {}
    if text.startswith("---"):
        _, head, body = text.split("---", 2)
        for line in head.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
        return meta, body
    return meta, text


def render_markdown(doc, body: str, base: Path) -> None:
    lines = body.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            add_code(doc, block)
            i += 1
            continue
        if m := re.match(r"^(#{1,3}) (.+)$", stripped):
            doc.add_heading(m.group(2), level=len(m.group(1)))
            i += 1
            continue
        if stripped.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue
        if m := re.match(r"^!\[(.*)\]\((.+)\)$", stripped):
            add_image(doc, m.group(1), m.group(2), base)
            i += 1
            continue
        if stripped.startswith(">"):
            text = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                text.append(lines[i].strip().lstrip(">").strip())
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.5)
            left_border(p, "BF8700")
            add_inline(p, " ".join(text))
            continue
        if re.match(r"^(- |\d+\. )", stripped):
            first_numbered = True
            while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i].strip()):
                item = lines[i].strip()
                numbered = bool(re.match(r"^\d+\. ", item))
                style = "List Number" if numbered else "List Bullet"
                p = doc.add_paragraph(style=style)
                p.paragraph_format.space_after = Pt(2)
                if numbered and first_numbered:
                    restart_numbering(doc, p)
                    first_numbered = False
                add_inline(p, re.sub(r"^(- |\d+\. )", "", item))
                i += 1
            doc.paragraphs[-1].paragraph_format.space_after = Pt(8)
            continue
        para = [stripped]
        i += 1
        while (
            i < len(lines)
            and lines[i].strip()
            and not re.match(r"^(#|\||>|- |\d+\. |```|!\[)", lines[i].strip())
        ):
            para.append(lines[i].strip())
            i += 1
        add_inline(doc.add_paragraph(), " ".join(para))


def title_page(doc, meta: dict) -> None:
    for _ in range(6):
        doc.add_paragraph()
    title, _, sub = meta.get("title", "").partition(" — ")
    p = doc.add_paragraph()
    run = p.add_run(title)
    run.font.size = Pt(34)
    run.bold = True
    run.font.color.rgb = ACCENT
    p = doc.add_paragraph()
    run = p.add_run(sub)
    run.font.size = Pt(20)
    run.font.color.rgb = ACCENT
    p = doc.add_paragraph()
    run = p.add_run(meta.get("subtitle", ""))
    run.font.size = Pt(13)
    run.font.color.rgb = RGBColor(0x57, 0x60, 0x6A)
    for _ in range(10):
        doc.add_paragraph()
    p = doc.add_paragraph()
    run = p.add_run(f"Version {meta.get('version', '')} — {date.today():%d/%m/%Y}")
    run.font.size = Pt(11)
    p.add_run().add_break(WD_BREAK.PAGE)
    p = doc.add_paragraph()
    run = p.add_run("Sommaire")
    run.bold = True
    run.font.size = Pt(18)
    run.font.color.rgb = ACCENT
    add_field(
        doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u', "Sommaire : clic droit > Mettre à jour"
    )
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def footer(doc, label: str) -> None:
    section = doc.sections[0]
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{label} — page ")
    run.font.size = Pt(8)
    add_field(p, "PAGE", "1")
    for r in p.runs:
        r.font.size = Pt(8)
        r.font.color.rgb = RGBColor(0x57, 0x60, 0x6A)


def build(src_name: str, out_name: str) -> Path:
    meta, body = parse_front_matter((SRC / src_name).read_text(encoding="utf-8"))
    doc = Document()
    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21.0)  # A4
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Cm(2.2))
    setup_styles(doc)
    title_page(doc, meta)
    render_markdown(doc, body, DOCS)
    doc.add_section(WD_SECTION.NEW_PAGE)
    doc.add_heading("Journal des modifications", level=1)
    render_markdown(doc, (SRC / "journal_modifications.md").read_text(encoding="utf-8"), DOCS)
    footer(doc, meta.get("title", "TradingBot"))
    update_fields_on_open(doc)
    out = DOCS / out_name
    doc.save(out)
    return out


def main() -> None:
    subprocess.run([sys.executable, str(DOCS / "make_figures.py")], check=True)
    for src, out in OUTPUTS.items():
        print("généré :", build(src, out))


if __name__ == "__main__":
    main()
