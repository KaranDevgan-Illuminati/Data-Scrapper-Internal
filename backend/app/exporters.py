"""CSV / JSON / XLSX / MD exporters for extraction results."""
from __future__ import annotations
import io
import json
from typing import List, Dict, Any, Tuple, Optional
import pandas as pd


def to_csv(rows: List[Dict[str, Any]], columns: Optional[List[str]] = None) -> bytes:
    df = pd.DataFrame(rows, columns=columns) if columns else pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


def to_json(rows: List[Dict[str, Any]]) -> bytes:
    return json.dumps(rows, indent=2, default=str).encode("utf-8")


def to_xlsx(rows: List[Dict[str, Any]], columns: Optional[List[str]] = None) -> bytes:
    df = pd.DataFrame(rows, columns=columns) if columns else pd.DataFrame(rows)
    buf = io.BytesIO()
    df.to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    return buf.getvalue()


def to_markdown(rows: List[Dict[str, Any]], columns: Optional[List[str]] = None) -> bytes:
    if not rows:
        return b"(empty)"
    cols = columns or list(rows[0].keys())
    lines = ["| " + " | ".join(cols) + " |",
             "| " + " | ".join(["---"] * len(cols)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")).replace("\n", " ") for c in cols) + " |")
    return "\n".join(lines).encode("utf-8")


def export(fmt: str, rows, columns=None) -> Tuple[bytes, str, str]:
    """Return (bytes, media_type, ext)."""
    fmt = fmt.lower()
    if fmt == "csv":
        return to_csv(rows, columns), "text/csv", "csv"
    if fmt == "json":
        return to_json(rows), "application/json", "json"
    if fmt == "xlsx":
        return to_xlsx(rows, columns), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    if fmt == "md":
        return to_markdown(rows, columns), "text/markdown", "md"
    raise ValueError(f"Unknown format: {fmt}")
