"""Convert FlatFlow_Specyfikacja_Final.docx to Markdown (stdlib only).

Usage: python docx_to_md.py <spec.docx> <out.md>

The header of the output records the SHA-256 of the source, which the SessionStart hook
(.kiro/hooks/session_start.ps1) compares with the file on disk.
"""

from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def run_text(run: ET.Element) -> str:
    parts = []
    for node in run:
        if node.tag == W + "t":
            parts.append(node.text or "")
        elif node.tag == W + "br":
            parts.append("\n")
        elif node.tag == W + "tab":
            parts.append("\t")
    return "".join(parts)


def para_text(p: ET.Element) -> tuple[str, bool]:
    """Text of a paragraph and whether every non-blank run is bold."""
    texts, bold = [], True
    for run in p.iter(W + "r"):
        t = run_text(run)
        texts.append(t)
        if t.strip():
            b = run.find(f"{W}rPr/{W}b")
            if b is None or b.get(W + "val") in ("0", "false"):
                bold = False
    return "".join(texts), bold


def para_md(p: ET.Element) -> str:
    text, bold = para_text(p)
    if not text.strip():
        return ""
    style = p.find(f"{W}pPr/{W}pStyle")
    if style is not None and style.get(W + "val", "").startswith("List"):
        return "- " + text.strip()
    if text.count("\n") >= 2:
        return "```text\n" + text.strip("\n") + "\n```"
    if bold and len(text) < 140 and "\n" not in text:
        level = "##" if re.match(r"^\d+\.\s", text) else "###"
        return f"{level} {text.strip()}"
    return text.strip()


def cell_md(tc: ET.Element) -> str:
    lines = [para_text(p)[0].strip() for p in tc.iter(W + "p")]
    return "<br>".join(line.replace("\n", "<br>") for line in lines if line).replace("|", "\\|")


def table_md(tbl: ET.Element) -> str:
    rows = [[cell_md(tc) for tc in tr.findall(W + "tc")] for tr in tbl.findall(W + "tr")]
    if len(rows) == 1 and len(rows[0]) == 1:  # a framed box, not a table
        return "\n\n".join(filter(None, (para_md(p) for p in tbl.iter(W + "p"))))
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def main(src: Path, dst: Path) -> None:
    data = src.read_bytes()
    body = ET.fromstring(zipfile.ZipFile(src).read("word/document.xml")).find(W + "body")
    assert body is not None
    blocks = []
    for child in body:
        if child.tag == W + "p":
            blocks.append(para_md(child))
        elif child.tag == W + "tbl":
            blocks.append(table_md(child))
    header = (
        f"<!-- Wygenerowane z {src.name} (sha256={hashlib.sha256(data).hexdigest()}).\n"
        "     Nie edytuj ręcznie: źródłem prawdy jest .docx. Regeneracja: skill spec-sync. -->\n"
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(header + "\n" + "\n\n".join(b for b in blocks if b) + "\n", encoding="utf-8")
    print(f"{dst}: {len(blocks)} blocks")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
