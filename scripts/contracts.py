import json
from pathlib import Path
from uuid import UUID

from margin.adapters.csv_import import parse
from margin.application.contracts import Report
from margin.domain.statements import CATEGORIES, COVERAGE, ENGINE, SOURCES, Inputs, compare, review
from margin.http.main import app

web = Path("apps/web")
schema = app.openapi()
paths = schema["paths"]
drafts = "/api/v1/businesses/{business_id}/drafts"
paths[drafts]["post"]["requestBody"]["content"].update(
    paths[drafts + "/import"]["post"]["requestBody"]["content"]
)
Path("openapi.json").write_text(json.dumps(schema, indent=2) + "\n")
(web / "src/api/catalog.json").write_text(
    json.dumps({"categories": CATEGORIES, "coverage": COVERAGE, "sources": SOURCES}, indent=2)
    + "\n"
)
lines = parse(Path("tests/fixtures/fixture-a.csv").read_bytes(), {})
reports = []
# Synthetic months ending in fixture A. Each row overrides source cents by stable key.
months = [
    {"4000": "8650000", "5000": "3500000", "6000": "3450000"},
    {"4000": "9100000", "5000": "3450000"},
    {"4000": "8850000", "6000": "3525000", "7100": "360000"},
    {"4000": "9400000", "5000": "3600000", "6000": "3460000"},
    {"4000": "9200000", "5000": "3540000", "6000": "3550000", "7100": "380000", "7500": "180000"},
    {},
]
for i, changes in enumerate(months, 1):
    data = Inputs(
        basis="accrual",
        convention="magnitudes",
        attested=True,
        lines=[
            x.model_copy(
                update={"source": changes.get(x.key, x.source), "origin": "manual", "row": None}
            )
            for x in lines
        ],
    )
    result = review(data, False)
    assert not result.errors
    reports.append(
        Report(
            id=UUID(int=i),
            sequence=1,
            month=f"2026-{i:02}",
            inputs=data,
            imported=False,
            totals=result.totals,
            normalized=result.normalized,
            source=result.source,
            gaps=result.gaps,
            engine=ENGINE,
            zone="America/Los_Angeles",
            warnings=[],
        )
    )
bridges = {
    f"{a.id}/{b.id}": compare(a.totals, b.totals, a.inputs.lines, b.inputs.lines).model_dump()
    for a in reports
    for b in reports
    if a != b
}
(web / "public/sample.json").write_text(
    json.dumps(
        {"reports": [r.model_dump(mode="json") for r in reports], "bridges": bridges},
        separators=(",", ":"),
    )
    + "\n"
)
