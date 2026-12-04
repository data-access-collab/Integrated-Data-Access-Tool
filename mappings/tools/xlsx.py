"""Minimal, dependency-free .xlsx reader (values only).

Reads every sheet of a workbook into a list of rows, each row a list of cell
strings (``None`` for empty cells). Formulas are returned as their cached value.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
_M = "{%s}" % NS["m"]


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group()
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_workbook(path: str | Path) -> dict[str, list[list[str | None]]]:
    """Return ``{sheet name: rows}`` in workbook order."""
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(_M + "t")))

        rels_root = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rels = {r.get("Id"): r.get("Target") for r in rels_root}

        sheets: dict[str, list[list[str | None]]] = {}
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        for sheet in wb.find("m:sheets", NS):
            target = rels[sheet.get("{%s}id" % NS["r"])].lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            rows: list[list[str | None]] = []
            for row in ET.fromstring(z.read(target)).iter(_M + "row"):
                values: dict[int, str] = {}
                for cell in row.findall("m:c", NS):
                    v = cell.find("m:v", NS)
                    kind = cell.get("t")
                    if kind == "s" and v is not None:
                        value = shared[int(v.text)]
                    elif kind == "inlineStr":
                        value = "".join(t.text or "" for t in cell.iter(_M + "t"))
                    else:
                        value = v.text if v is not None else None
                    if value not in (None, ""):
                        values[_col_index(cell.get("r"))] = value
                if values:
                    rows.append([values.get(i) for i in range(max(values) + 1)])
            sheets[sheet.get("name")] = rows
    return sheets
