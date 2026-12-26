import csv
import io
import re
from decimal import Decimal

from pydantic import ValidationError

from margin.application.errors import Problem
from margin.domain.statements import CATEGORIES, Line

MAX_BYTES = 2 * 1024 * 1024
NUMBER = r"(?:[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?"


def parse_amount(value: str) -> str:
    if not re.fullmatch(rf"(?:-?{NUMBER}|\({NUMBER}\))", value) or len(value) > 25:
        raise ValueError
    number = Decimal(value.strip("()").replace(",", ""))
    return str(int(number * (-100 if value.startswith("(") else 100)))


def parse(raw: bytes, columns: dict[str, str]) -> list[Line]:
    if len(raw) > MAX_BYTES:
        raise Problem(413, "Choose a CSV up to 2 MiB.")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Problem(422, "Export as UTF-8 CSV.") from exc
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", content):
        raise Problem(422, "Binary content is unsupported.")
    # Bound work before csv.reader allocates a list for each column. Strict mode
    # alone permits stray quotes in unquoted fields.
    field = re.compile(r'(?:"(?:[^"]|"")*+"|[^",\r\n]*+)(,|\r?\n|$)')
    position = 0
    row = columns_seen = 1
    while position < len(content):
        match = field.match(content, position)
        if not match or match.end() - position > 1028:
            raise Problem(422, f"Row {row} · check quoting and field size.")
        position = match.end()
        if match[1] == ",":
            columns_seen += 1
            if columns_seen > 12:
                raise Problem(422, f"Row {row} · use at most 12 columns.")
        else:
            row += 1
            columns_seen = 1
            if row > 2002:
                raise Problem(413, "Use at most 2,000 data rows.")
    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    try:
        headers = [h.strip().lower() for h in next(reader, [])]
        if (
            not 2 <= len(headers) <= 12
            or len(set(headers)) != len(headers)
            or any(not h or len(h) > 64 for h in headers)
        ):
            raise Problem(422, "Use 2–12 distinct column names.")
        if any(
            re.search(
                r"employee|customer|ssn|social security|password|secret|token|email|phone|address|routing|card number|api key|private key|bank account|date of birth",
                re.sub(r"[_-]+", " ", h),
            )
            for h in headers
        ):
            raise Problem(422, "Remove personal data and credentials. Use aggregate accounts only.")
        names = {
            k: columns.get(k, k).strip().lower()
            for k in ("label", "amount", "account_key", "category")
        }
        if not {names["label"], names["amount"]} <= set(headers) or len(set(names.values())) < 4:
            raise Problem(422, "Map distinct label and amount columns or use the template.")
        result = []
        for n, values in enumerate(reader, 2):
            if n > 2001:
                raise Problem(413, "Use at most 2,000 data rows.")
            if len(values) != len(headers) or any(len(v) > 512 for v in values):
                raise Problem(422, f"Row {n} · check column count and field lengths.")
            record = dict(zip(headers, values, strict=True))
            label, value, key, category = (record.get(h, "").strip() for h in names.values())
            if category and category not in CATEGORIES:
                raise Problem(
                    422,
                    f"Row {n} · unknown category. Use a template code or leave blank for mapping.",
                )
            if not label or re.search(
                r"\S+@\S+\.\S+|\b\d{3}-\d{2}-\d{4}\b|PRIVATE KEY", label + key
            ):
                raise Problem(422, f"Row {n} · use a non-personal account label and key.")
            try:
                cents = parse_amount(value) if value else None
                result.append(
                    Line.model_validate(
                        {
                            "origin": "csv",
                            "row": n,
                            "label": label,
                            "key": key,
                            "source_key": key,
                            "source": cents,
                            "category": category if category in CATEGORIES else None,
                        }
                    )
                )
            except (ValueError, ValidationError) as exc:
                raise Problem(
                    422,
                    f"Row {n} · check amount (USD, up to two decimals), label (160) and key (64).",
                ) from exc
    except csv.Error as exc:
        raise Problem(422, "Malformed CSV. Check quoting and field size.") from exc
    if not result:
        raise Problem(422, "Add at least one data row.")
    return result
