"""Transient extraction. No uploaded file, provider payload or evidence text is stored."""

import csv
import io
import re
import subprocess
import sys
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal

from margin.application.errors import Problem
from margin.domain.invoice import Invoice
from margin.domain.menu import Mix, Sale
from margin.domain.statements import Model

from .csv_import import MAX_BYTES, parse_amount

PDF_SLOT = BoundedSemaphore(1)
HEADER = "supplier,number,issued,due,tax,freight,fees,credits,total,description,quantity,size,unit,unit_price"
POS = "item,day,quantity,returned,refunds,discounts,net"


class Extraction(Model):
    invoice: Invoice | None = None
    mix: Mix | None = None
    evidence: list[str]
    uncertain: list[str]


def records(raw: bytes, header: str, limit: int) -> list[dict[str, str]]:
    try:
        text = raw.decode("utf-8-sig")
        if (
            re.search(
                r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|@|PRIVATE KEY|\b\d{3}-\d{2}-\d{4}\b",
                text,
            )
            or text.count(",") > 30000
        ):
            raise ValueError
        # strict=True alone accepts stray quotes in unquoted fields.
        field = re.compile(r'(?:"(?:[^"]|"")*+"|[^",\r\n]*+)(,|\r?\n|$)')
        offset = 0
        while offset < len(text):
            match = field.match(text, offset)
            if not match or match.end() - offset > 324:
                raise ValueError
            offset = match.end()
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        names = next(reader, [])
        if sorted(names) != sorted(header.split(",")):
            raise ValueError
        rows: list[dict[str, str]] = []
        for row in reader:
            if len(rows) >= limit or len(row) != len(names) or any(len(s) > 160 for s in row):
                raise ValueError
            rows.append(dict(zip(names, row, strict=True)))
        if not rows:
            raise ValueError
        return rows
    except (csv.Error, ValueError) as exc:
        raise Problem(
            422, f"Use the UTF-8 template with 1–{limit} aggregate rows. Remove sensitive data."
        ) from exc


def pdf(raw: bytes) -> list[dict[str, str]]:
    if not PDF_SLOT.acquire(blocking=False):
        raise Problem(429, "Another PDF is being reviewed. Retry shortly.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("pdf_text.py"))],
            env={},
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=True,
        )
        lines = result.stdout.decode().splitlines()
    except (subprocess.SubprocessError, UnicodeError, OSError) as exc:
        raise Problem(
            422, "Could not safely read this PDF. Use up to five text pages or enter manually."
        ) from exc
    finally:
        PDF_SLOT.release()
    fields = {}
    items = []
    aliases = {
        "vendor": "supplier",
        "invoice": "number",
        "date": "issued",
        "delivery": "freight",
        "balance": "total",
    }
    for line in lines:
        if len(line) > 1024 or re.search(r"\S@\S|PRIVATE KEY|\b\d{3}-\d{2}-\d{4}\b", line):
            raise Problem(422, "Remove personal information and use short aggregate descriptions.")
        parts = [v.strip() for v in re.split(r"[|;]", line)]
        if len(parts) == 6 and parts[0].lower() in ("item", "product"):
            items.append(
                dict(
                    zip(
                        ("description", "quantity", "size", "unit", "unit_price"),
                        parts[1:],
                        strict=True,
                    )
                )
            )
        elif parts[0].lower() in ("item", "product"):
            raise Problem(422, "Incomplete PDF item. Check the document or enter manually.")
        elif match := re.fullmatch(r"([A-Za-z]+)\s*[:=]\s*(.+)", line):
            field = match[1].lower()
            key = aliases.get(field, field)
            if key in HEADER.split(",")[:9]:
                if key in fields:
                    raise Problem(
                        422, "Duplicate invoice field. Check the document or enter manually."
                    )
                fields[key] = match[2].strip()
    if not 1 <= len(items) <= 100:
        raise Problem(
            422,
            "No supported text items found. Scans are unreadable. Enter manually or use the CSV template.",
        )
    return [fields | item for item in items]


def iso_day(value: str) -> bool:
    return re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is not None


def extract(raw: bytes, kind: Literal["invoice", "mix"], filename: str) -> Extraction:
    if not raw or len(raw) > MAX_BYTES:
        raise Problem(413, "Choose a nonempty file up to 2 MiB.")
    is_pdf = filename.lower().endswith(".pdf")
    if (
        is_pdf != (raw.startswith(b"%PDF-"))
        or (is_pdf and kind != "invoice")
        or (not is_pdf and not filename.lower().endswith(".csv"))
    ):
        raise Problem(422, "Check the file type and extension.")
    try:
        if kind == "mix":
            rows = records(raw, POS, 500)
            if any(not iso_day(row["day"]) for row in rows):
                raise ValueError
            sales = [
                Sale.model_validate(
                    row
                    | {
                        "refunds": parse_amount(row["refunds"]),
                        "discounts": parse_amount(row["discounts"]),
                        "net": parse_amount(row["net"]) if row["net"] else None,
                    }
                )
                for row in rows
            ]
            month = rows[0]["day"][:7]
            return Extraction(
                mix=Mix(name="POS " + month, month=month, kind="mix", sales=sales),
                evidence=[f"{len(rows)} CSV rows in source order"],
                uncertain=["Recipe matches", "Missing net sales use list prices"],
            )
        rows = pdf(raw) if is_pdf else records(raw, HEADER, 100)
        metadata = {k: rows[0].get(k, "") for k in HEADER.split(",")[:9]}
        if not iso_day(metadata["issued"]) or (metadata["due"] and not iso_day(metadata["due"])):
            raise ValueError
        if any(r.get(k, "") != v for r in rows for k, v in metadata.items()):
            raise ValueError
        items = [
            {k: r[k] for k in ("description", "quantity", "unit", "size")}
            | {"unit_price": parse_amount(r["unit_price"])}
            for r in rows
        ]
        amounts = {
            k: parse_amount(metadata[k]) if metadata[k] else None
            for k in ("tax", "fees", "freight", "credits", "total")
        }
        bill = Invoice.model_validate(
            metadata
            | amounts
            | {
                "due": metadata["due"] or None,
                "kind": "invoice",
                "status": "unpaid",
                "items": items,
                "portions": "1",
                "extraction": "pdf-1" if is_pdf else "csv-1",
            }
        )
        return Extraction(
            invoice=bill,
            evidence=[f"{k} = {v}" for k, v in metadata.items()]
            + [
                f"{i} · {r['description']} · {r['quantity']} × {r['size']} {r['unit']} @ {r['unit_price']}"
                for i, r in enumerate(rows, 1)
            ],
            uncertain=["Payment status (assumed unpaid)", "Ingredient mapping and usable yield"]
            + (HEADER.split(",") if is_pdf else []),
        )
    except (ValueError, KeyError) as exc:
        raise Problem(
            422,
            "Check dates, units, amounts and invoice fields against the template or enter manually.",
        ) from exc
