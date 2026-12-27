"""Planning commands share authorization, serialization, receipts and audit with actuals."""

from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import Field

from margin.domain.outcomes import Expectation
from margin.domain.planning import (
    ENGINE,
    Baseline,
    InvalidPlan,
    Scenario,
    baseline,
    check_calendar,
    project,
)
from margin.domain.statements import Label, Model, Month

from .errors import Problem
from .service import Service, digest, match


class Source(Model):
    baseline: Baseline
    current_revision: UUID


class Preview(Source, Expectation):
    preview_hash: str


class SavePlan(Model):
    inputs: Scenario
    name: Annotated[Label, Field(min_length=1)]
    target_month: Month
    preview_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    rebase_from: UUID | None = None
    upgrade_from: str | None = Field(None, max_length=64)


class Summary(Model):
    plan_id: UUID
    id: UUID
    sequence: int
    previous_id: UUID | None
    name: str
    target_month: Month
    baseline_id: UUID
    current_revision: UUID
    month: str
    basis: str
    imported: bool
    revision_number: int
    mode: str
    engine: str
    created_at: datetime
    latest: int
    delta: str
    retired: bool


class Listing(Summary):
    outcome_status: str


class Version(Summary):
    preview: Preview


class Selection(Model):
    versions: list[UUID] = Field(min_length=1, max_length=3)


SUMMARY = """
SELECT v.plan_id,v.id,v.sequence,v.previous_id,v.name,to_char(v.target,'YYYY-MM') target_month,
v.baseline_id,p.current_revision_id current_revision,to_char(p.month,'YYYY-MM') AS month,
r.sequence revision_number,r.inputs->'data'->>'basis' basis,r.source_hash IS NOT NULL imported,
v.mode,v.engine,v.created_at,t.version latest,v.snapshot->'result'->>'profit_delta_cents' delta,
v.engine<>:engine retired
"""
JOINS = """
FROM plan_versions v JOIN plans t ON t.business_id=v.business_id AND t.id=v.plan_id
JOIN revisions r ON r.business_id=v.business_id AND r.id=v.baseline_id
JOIN periods p ON p.business_id=v.business_id AND p.id=r.period_id
"""
SCOPE = " WHERE v.business_id=:b"


class Decisions(Service):
    def source(self, id: UUID) -> Source:
        r = self.report(id)
        context = self.db.one(
            """SELECT p.location_id,p.current_revision_id FROM periods p JOIN revisions r
            ON r.business_id=p.business_id AND r.period_id=p.id WHERE p.business_id=:b AND r.id=:id""",
            id=id,
        )
        try:
            frozen = baseline(
                id,
                r.sequence,
                r.month,
                context["location_id"],
                r.zone,
                r.engine,
                r.imported,
                r.inputs,
                r.normalized,
                r.totals,
                r.warnings,
            )
        except InvalidPlan as exc:
            raise Problem(409, str(exc)) from exc
        return Source(baseline=frozen, current_revision=context["current_revision_id"])

    def preview(self, data: Scenario) -> Preview:
        source = self.source(data.baseline_revision_id)
        if source.current_revision != data.baseline_revision_id:
            raise Problem(
                409, "The statement changed. Review the corrected month before recalculating."
            )
        try:
            result = project(source.baseline, data)
        except InvalidPlan as exc:
            raise Problem(422, str(exc)) from exc
        return Preview(
            baseline=source.baseline,
            current_revision=source.current_revision,
            inputs=data,
            result=result,
            engine_version=ENGINE,
            preview_hash=digest(
                {
                    "engine_version": ENGINE,
                    "inputs": data.model_dump(mode="json", exclude_none=True),
                }
            ),
        )

    def summaries(self, plan: UUID | None, offset: int, target: str | None = None) -> list[Listing]:
        condition = " AND v.plan_id=:plan" if plan else " AND v.id=t.current_id"
        if target:
            condition = " AND v.target=cast(:target as date)"
        # now() reflects transaction start, which can precede the business lock.
        order = "v.sequence DESC" if plan else "v.created_at DESC,v.id"
        rows = self.db.rows(
            SUMMARY
            + """, CASE
          WHEN actual.current_revision_id IS NULL THEN 'Awaiting statement'
          WHEN reported.inputs->'data'->>'basis'='unknown'
            OR reported.inputs->'data'->>'basis' IS DISTINCT FROM r.inputs->'data'->>'basis'
            OR reported.inputs->>'zone' IS DISTINCT FROM r.inputs->>'zone'
            OR reported.engine_version<>r.engine_version THEN 'Comparison unavailable'
          WHEN EXISTS(SELECT FROM outcome_reviews o WHERE o.business_id=:b AND o.version_id=v.id
            AND o.revision_id=actual.current_revision_id) THEN 'Reviewed'
          WHEN EXISTS(SELECT FROM outcome_reviews o WHERE o.business_id=:b AND o.version_id=v.id)
            THEN 'Updated actuals' ELSE 'Ready to review' END outcome_status
          """
            + JOINS
            + """LEFT JOIN periods actual ON actual.business_id=v.business_id
            AND actual.location_id=p.location_id AND actual.month=v.target
            LEFT JOIN revisions reported ON reported.business_id=v.business_id AND reported.id=actual.current_revision_id"""
            + SCOPE
            + condition
            + f" ORDER BY {order} LIMIT 50 OFFSET :offset",
            engine=ENGINE,
            offset=offset,
            target=target + "-01" if target else None,
            plan=plan,
        )
        if plan and not rows:
            self.db.one(
                "SELECT 1 FROM plans WHERE business_id=:b AND id=:plan AND current_id IS NOT NULL",
                plan=plan,
            )
        return [Listing.model_validate(row) for row in rows]

    def version(self, plan: UUID | None, version: UUID | None) -> Version:
        condition = " AND v.plan_id=:plan" if plan else ""
        condition += " AND v.id=:id" if version else " AND v.id=t.current_id"
        row = self.db.one(
            SUMMARY + ",v.snapshot" + JOINS + SCOPE + condition,
            plan=plan,
            id=version,
            engine=ENGINE,
        )
        return Version(
            **{k: v for k, v in row.items() if k != "snapshot"},
            preview=Preview.model_validate(
                {**row["snapshot"], "current_revision": row["current_revision"]}
            ),
        )

    def compare_plans(self, body: Selection) -> list[Version]:
        if len(set(body.versions)) != len(body.versions):
            raise Problem(422, "Choose distinct versions.")
        versions = [self.version(None, id) for id in body.versions]
        if len({(v.baseline_id, v.mode, v.target_month) for v in versions}) != 1:
            raise Problem(
                422, "Choose the same published revision, decision type and target month."
            )
        return versions

    def save(
        self, data: SavePlan, key: UUID, plan: UUID | None = None, tag: str | None = None
    ) -> Version:
        payload = [plan, tag, data.model_dump()]
        if replay := self.replay("decision", key, payload, Version):
            return replay
        previous = None
        sequence = 1
        expected_rebase = None
        expected_upgrade = None
        if plan:
            old = self.version(plan, None)
            match(tag, old.sequence)
            previous = old.id
            sequence = old.sequence + 1
            if data.inputs.mode != old.mode:
                raise Problem(409, "Save a different decision type as a new alternative.")
            if old.retired:
                expected_upgrade = old.engine
            if old.baseline_id != data.inputs.baseline_revision_id:
                if old.current_revision != data.inputs.baseline_revision_id:
                    raise Problem(409, "Only a correction to this month can replace its baseline.")
                expected_rebase = old.id
        if expected_rebase != data.rebase_from or expected_upgrade != data.upgrade_from:
            raise Problem(409, "Review and confirm the baseline or model change before saving.")
        try:
            check_calendar(data.inputs, data.target_month)
        except InvalidPlan as exc:
            raise Problem(422, str(exc)) from exc
        preview = self.preview(data.inputs)
        if data.preview_hash != preview.preview_hash:
            raise Problem(409, "Preview changed. Recalculate and review before saving.")
        if not plan:
            plan = uuid4()
            self.db.run("INSERT INTO plans(business_id,id) VALUES(:b,:plan)", plan=plan)
        id = uuid4()
        self.db.run(
            """INSERT INTO plan_versions(business_id,id,plan_id,sequence,previous_id,baseline_id,
            author,name,target,mode,engine,preview_hash,snapshot)
            VALUES(:b,:id,:plan,:seq,:prev,:base,:s,:name,cast(:target as date),:mode,:engine,:hash,cast(:snapshot as jsonb))""",
            id=id,
            plan=plan,
            seq=sequence,
            prev=previous,
            base=data.inputs.baseline_revision_id,
            name=data.name,
            target=data.target_month + "-01",
            mode=data.inputs.mode,
            engine=ENGINE,
            hash=preview.preview_hash,
            snapshot=preview.model_dump_json(),
        )
        self.db.run(
            "UPDATE plans SET version=:seq,current_id=:id WHERE business_id=:b AND id=:plan",
            seq=sequence,
            id=id,
            plan=plan,
        )
        self.db.audit("rebase" if expected_rebase else "decision", id, previous)
        return self.record("decision", key, payload, id, self.version(plan, id))
