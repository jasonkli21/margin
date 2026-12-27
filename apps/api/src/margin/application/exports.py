"""Bounded report preparation. Only the completed byte buffer leaves the transaction."""

import csv
import io
import json
import unicodedata
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from margin.domain.planning import FullMonth

from .contracts import Report
from .decisions import Selection, Version
from .errors import Problem
from .outcomes import Outcomes, ReviewPage

LIMIT = 24 * 1024 * 1024
FILES = {
    "workspace_versions": "Forecast, budget, cash, tracking, menu, intake and dismissed evidence in save order",
    "businesses": "Settings and reporting defaults",
    "locations": "Restaurant location",
    "accounts": "Account keys",
    "mapping_versions": "Confirmed mapping history",
    "recurring_rules": "Recurring suggestions by version",
    "periods": "Months and current revision pointers",
    "drafts": "Saved draft headers and controls",
    "draft_lines": "Unpublished rows by parent and position",
    "revisions": "Published headers, controls and frozen totals",
    "statement_lines": "Published rows by parent and position",
    "plans": "Decision pointers",
    "plan_versions": "Assumptions, components and frozen results",
    "outcome_reviews": "Implementation answers and frozen comparisons",
}
# Opt in to new columns explicitly, especially if a later migration adds
# internal metadata to an owner-visible relation.
LINE_COLUMNS = "id,parent_id,position,source_cents,cents,mapping_id,rule_id,rule_version,details"
COLUMNS = {
    "workspace_versions": "id,kind,title,source_key,sequence,previous_id,zone,created_at,fingerprint,preview_hash,inputs,result",
    "businesses": "name,zone,basis,currency,version,rules_version",
    "locations": "id,name,zone",
    "accounts": "id,account_key",
    "mapping_versions": "id,account_id,version,label,category,convention",
    "recurring_rules": "id,version,label,account_key,category,cents,starts,ends",
    "periods": "id,location_id,month,current_revision_id,lock_version",
    "drafts": "id,period_id,version,base_revision_id,source_hash,inputs,updated_at,grace_until",
    "draft_lines": LINE_COLUMNS,
    "revisions": "id,period_id,sequence,published_at,replaces_id,engine_version,source_hash,inputs,totals",
    "statement_lines": LINE_COLUMNS,
    "plans": "id,current_id,version",
    "plan_versions": "id,plan_id,sequence,previous_id,baseline_id,name,target,mode,engine,preview_hash,snapshot,created_at",
    "outcome_reviews": "id,version_id,revision_id,status,reviewed_at,snapshot",
}


def bounded(size: int) -> None:
    if size > LIMIT:
        raise Problem(
            413,
            "Export exceeds the 24 MiB preparation limit. Contact support for a complete offline export.",
        )


def safe(value: str) -> str:
    for char in value:
        if char.isspace() or unicodedata.category(char).startswith("C"):
            continue
        if char in "=+-@＝＋－＠":
            return "'" + value
        break
    return value


class Sheet:
    def __init__(self) -> None:
        self.buffer = io.StringIO(newline="")
        self.writer = csv.writer(self.buffer)

    def row(self, *cells: object) -> None:
        self.writer.writerow([safe(x) if isinstance(x, str) else x for x in cells])
        bounded(self.buffer.tell())

    def content(self) -> bytes:
        raw = self.buffer.getvalue().encode()
        bounded(len(raw))
        return raw


def statement(report: Report) -> bytes:
    out = Sheet()
    data = report.inputs
    out.row(
        "Month", "Basis", "Zone", "Revision", "ID", "Status", "Engine", "Convention", "Currency"
    )
    out.row(
        report.month,
        data.basis,
        report.zone,
        report.sequence,
        report.id,
        "Reconciled CSV" if report.imported else "Self-reported",
        report.engine,
        data.convention,
        "USD",
    )
    out.row(
        "Kind",
        "Origin",
        "Account",
        "Label",
        "Category",
        "Source cents",
        "Normalized cents",
        "Reason",
        "Subtotal",
    )
    for line, amount in zip(data.lines, report.normalized, strict=True):
        out.row(
            "Excluded"
            if not line.included
            else "Adjustment"
            if line.origin == "adjustment"
            else "Included",
            line.origin,
            line.key,
            line.label,
            line.category,
            int(line.source) if line.source is not None else None,
            int(amount) if amount is not None else None,
            line.reason,
            line.subtotal,
        )
    out.row("Summary", "Measure", "Source cents", "After adjustments cents")
    for k, value in sorted(report.totals.amounts.items()):
        out.row("Total", k, int(report.source.amounts[k]), int(value))
    for k, v in sorted(data.coverage.items()):
        out.row("Coverage", k, v)
    out.row("Source control (cents)", "Net sales", "Net result")
    out.row(
        "Entered",
        int(data.sales_control) if data.sales_control else None,
        int(data.net_control) if data.net_control else None,
    )
    for warning in report.warnings:
        out.row("Warning", warning)
    return out.content()


def comparison(out: Sheet, v: Version, page: ReviewPage) -> None:
    p = v.preview
    out.row("Decision", "Version", "ID", "Mode", "Saved", "Engine", "Currency")
    out.row(v.name, v.sequence, v.id, v.mode, v.created_at, v.engine, "USD")
    out.row(
        "Baseline",
        v.month,
        v.revision_number,
        v.baseline_id,
        v.basis,
        p.baseline.zone,
        "Reconciled CSV" if v.imported else "Self-reported",
    )
    out.row("Baseline operating profit cents", int(p.baseline.totals.amounts["profit"]))
    out.row("Target month", v.target_month)
    for k, value in p.inputs.model_dump(exclude={"lines"}).items():
        unit = (
            "cents"
            if k.endswith("_cents")
            else "factor"
            if k in ("price", "volume", "contribution_rate")
            else "days"
            if k == "open_days"
            else "checks/day"
            if k in ("capacity", "staffing_threshold")
            else ""
        )
        out.row(
            "Assumption", k, int(value) if unit == "cents" and value is not None else value, unit
        )
    if isinstance(p.inputs, FullMonth):
        components = {c.ref: c for c in p.baseline.costs}
        projected = {e.ref: int(e.projected_cents) for e in p.result.effects}
        out.row(
            "Cost",
            "Ref",
            "Label",
            "Category",
            "Driver",
            "Fixed cents",
            "Multiplier",
            "Change cents",
            "Projected cents",
        )
        for line in p.inputs.lines:
            cost = components.get(line.ref)
            out.row(
                "Allocation",
                line.ref,
                cost.label if cost else None,
                cost.category if cost else None,
                line.driver,
                int(line.fixed_cents) if line.fixed_cents else None,
                line.multiplier,
                int(line.change_cents),
                projected.get(line.ref),
            )
    for k in ("sales_cents", "costs_cents", "profit_cents", "profit_delta_cents"):
        out.row("Projection", k, int(getattr(p.result, k)))
    if p.result.margin is not None:
        out.row("Projection", "Operating margin (%)", Decimal(p.result.margin))
    for name, t in (("Required sales", p.result.required), ("Profit goal", p.result.target)):
        if t:
            out.row(name, "Sales cents", "Daily cents", "Checks/day", "Whole checks/day")
            out.row(
                "Target",
                int(t.sales_cents) if t.sales_cents else None,
                int(t.daily_cents) if t.daily_cents else None,
                t.checks_per_day,
                t.whole_checks,
            )
            for reason in t.reasons:
                out.row("Warning", reason)
    result = page.outcome
    if result:
        a = result.actual
        out.row(
            "Reported",
            a.month,
            a.sequence,
            a.revision,
            a.basis,
            a.zone,
            "Reconciled CSV" if a.imported else "Self-reported",
            a.engine,
            a.published_at,
        )
        out.row("Outcome", result.engine, result.blocked)
        entry = next(
            (
                e
                for e in page.history
                if e.id == page.selected or (not page.selected and e.revision_id == a.revision)
            ),
            None,
        )
        out.row(
            "Review",
            entry.status if entry else "Unanswered",
            entry.reviewed_at if entry else None,
            entry.id if entry else None,
            entry.engine if entry else None,
        )
        out.row(
            "Measure", "Expected cents", "Reported cents", "Difference cents", "Profit effect cents"
        )
        for item in result.summary:
            out.row(
                item.label,
                int(item.planned),
                int(item.reported),
                int(item.difference),
                int(item.impact),
            )
        if result.baseline_change is not None:
            out.row("Reported profit change from baseline cents", int(result.baseline_change))
        if result.effects:
            out.row(
                "Bridge only",
                "Expected cents",
                "Reported cents",
                "Difference cents",
                "Profit effect cents",
            )
        for item in result.effects:
            out.row(
                item.label,
                int(item.planned),
                None if item.allowance else int(item.reported),
                None if item.allowance else int(item.difference),
                int(item.impact),
            )
        if result.matched_costs:
            out.row(
                "Matched subset already included above",
                "Expected cents",
                "Reported cents",
                "Difference cents",
                "Profit effect cents",
            )
            for item in result.matched_costs:
                out.row(
                    item.label,
                    int(item.planned),
                    int(item.reported),
                    int(item.difference),
                    int(item.impact),
                )
        if v.mode == "full" and not result.blocked:
            out.row(
                "Margin (% / percentage points)",
                *(
                    Decimal(n) if n is not None else None
                    for n in (result.planned_margin, result.reported_margin, result.points)
                ),
            )
    else:
        out.row("Awaiting statement")
    for warning in result.warnings if result else p.result.warnings:
        out.row("Warning", warning)


class Reports(Outcomes):
    def archive(self) -> bytes:
        # Single ordered cursor per relation. Bound decoded rows and encoded output.
        stream = io.BytesIO()
        manifest: dict[str, Any] = {}
        captured = self.db.one("SELECT clock_timestamp() t")["t"]
        size = 0
        with ZipFile(stream, "w", compression=ZIP_DEFLATED, compresslevel=2) as z:
            for table, description in FILES.items():
                count = 0
                filename = table + ".json"
                order = (
                    "business_id"
                    if table == "businesses"
                    else "id,version"
                    if table == "recurring_rules"
                    else "parent_id,position"
                    if table in ("draft_lines", "statement_lines")
                    else "ordinal"
                    if table == "workspace_versions"
                    else "id"
                )
                with z.open(filename, "w") as f:
                    f.write(b"[")
                    for row in self.db.iterate(
                        f"SELECT business_id,{COLUMNS[table]} FROM {table} WHERE business_id=:b ORDER BY {order}"
                    ):
                        item = {
                            k: str(v) if k.endswith("cents") and v is not None else v
                            for k, v in row.items()
                        }
                        raw = json.dumps(
                            item, default=str, ensure_ascii=False, sort_keys=True
                        ).encode()
                        size += len(raw) + 2
                        bounded(size)
                        if count:
                            f.write(b",")
                        f.write(raw)
                        count += 1
                    f.write(b"]")
                manifest[filename] = {"description": description, "count": count}
            z.writestr(
                "manifest.json",
                json.dumps(
                    {
                        "format": "margin-1",
                        "captured_at": captured,
                        "currency": "USD",
                        "amounts": "signed integer cents as strings",
                        "files": manifest,
                    },
                    default=str,
                ),
            )
        bounded(stream.tell())
        return stream.getvalue()

    def export(
        self,
        scope: str,
        revision: UUID | None,
        versions: list[UUID] | None,
        review: UUID | None,
        waiting: bool = False,
    ) -> tuple[bytes, UUID]:
        if waiting and (scope != "comparison" or revision or review):
            raise Problem(422, "Waiting applies only to comparisons without a target revision.")
        if scope == "statement" and revision and not versions and not review:
            raw = statement(self.report(revision))
        elif scope == "comparison" and versions and (not review or len(versions) == 1):
            sheet = Sheet()
            for v in self.compare_plans(Selection(versions=versions)):
                page = self.outcome(v, revision, review, history_limit=True)
                if waiting and page.current:
                    raise Problem(
                        409, "A statement was published. Reload to inspect it before exporting."
                    )
                comparison(sheet, v, page)
            raw = sheet.content()
        elif (
            scope == "workspace" and versions and len(versions) == 1 and not revision and not review
        ):
            from .workspace import Workspace
            from .workspace_csv import workspace_csv

            sheet = Sheet()
            workspace_csv(sheet, Workspace(self.db).get_work(versions[0]))
            raw = sheet.content()
        elif scope == "account" and not any((versions, revision, review)):
            raw = self.archive()
        else:
            raise Problem(422, "Check export scope and selected records.")
        ref = uuid4()
        self.db.audit("prepared_" + scope, ref)
        return raw, ref

    def completed(self, ref: UUID) -> None:
        self.db.one(
            """SELECT 1 FROM audit_events WHERE business_id=:b AND actor=:s
          AND object_id=:ref AND action IN ('prepared_workspace','prepared_account','prepared_statement','prepared_comparison')""",
            ref=ref,
        )
        self.db.run(
            """INSERT INTO pilot_events(business_id,event,ref)
          VALUES(:b,'export_completed',:ref) ON CONFLICT DO NOTHING""",
            ref=ref,
        )
