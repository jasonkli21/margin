from datetime import datetime
from typing import Literal
from uuid import UUID

from margin.domain.outcomes import Actual, Outcome, compare
from margin.domain.statements import Label, Model

from .decisions import Decisions, Selection, Version
from .errors import Problem


class Aligned(Version):
    outcome: Outcome | None


class ComparisonSelection(Selection):
    revision: UUID | None = None


class Answer(Model):
    version_id: UUID
    revision_id: UUID
    status: Literal["Implemented", "Partly implemented", "Not implemented", "Unsure"]


class Entry(Answer):
    id: UUID
    reviewed_at: datetime
    sequence: int
    engine: str


class ReviewPage(Model):
    version_id: UUID
    current: UUID | None
    current_sequence: int | None
    draft: UUID | None
    outcome: Outcome | None
    history: list[Entry]
    selected: UUID | None


class Confirmation(Model):
    name: Label


class Receipt(Model):
    receipt: UUID


ENTRY = """o.id,o.version_id,o.revision_id,o.status,o.reviewed_at,r.sequence,o.snapshot->>'engine' engine"""


class Outcomes(Decisions):
    def aligned(self, data: ComparisonSelection) -> list[Aligned]:
        return [
            Aligned(
                **v.model_dump(), outcome=self.outcome(v, data.revision, history_limit=True).outcome
            )
            for v in self.compare_plans(data)
        ]

    def outcome(
        self,
        v: Version,
        revision: UUID | None = None,
        review: UUID | None = None,
        *,
        history_limit: bool = False,
    ) -> ReviewPage:
        rows = self.db.rows(
            """SELECT p.current_revision_id,r.sequence,d.id draft FROM periods p
            LEFT JOIN revisions r ON r.business_id=p.business_id AND r.id=p.current_revision_id
            LEFT JOIN drafts d ON d.business_id=p.business_id AND d.period_id=p.id
            WHERE p.business_id=:b AND p.location_id=:location AND p.month=cast(:target as date)""",
            location=v.preview.baseline.location,
            target=v.target_month + "-01",
        )
        current = rows[0]["current_revision_id"] if rows else None
        # Export only needs the requested entry or the latest answer for this pair.
        restriction = ""
        if history_limit:
            restriction = " AND o.id=:review" if review else " AND o.revision_id=:rid"
        history = [
            Entry.model_validate(row)
            for row in self.db.rows(
                f"""SELECT {ENTRY}
          FROM outcome_reviews o JOIN revisions r ON r.business_id=o.business_id AND r.id=o.revision_id
          WHERE o.business_id=:b AND o.version_id=:v {restriction} ORDER BY o.reviewed_at DESC,o.id"""
                + (" LIMIT 1" if history_limit else ""),
                v=v.id,
                review=review,
                rid=revision or current,
            )
        ]
        selected = None
        result = None
        if review:
            saved = self.db.one(
                """SELECT snapshot,revision_id FROM outcome_reviews
              WHERE business_id=:b AND version_id=:v AND id=:id""",
                v=v.id,
                id=review,
            )
            if revision and revision != saved["revision_id"]:
                raise Problem(404, "Resource unavailable.")
            selected = review
            result = Outcome.model_validate(saved["snapshot"])
        elif rid := revision or current:
            row = self.db.one(
                """SELECT p.location_id,r.published_at,
              (SELECT first.published_at FROM revisions first WHERE first.business_id=:b
               AND first.period_id=r.period_id AND first.sequence=1) first_published_at FROM revisions r JOIN periods p
              ON r.business_id=p.business_id AND p.id=r.period_id WHERE r.business_id=:b AND r.id=:rid
              AND p.month=cast(:target as date) AND p.location_id=:location""",
                rid=rid,
                target=v.target_month + "-01",
                location=v.preview.baseline.location,
            )
            report = self.report(rid)
            actual = Actual(
                revision=rid,
                sequence=report.sequence,
                published_at=row["published_at"],
                first_published_at=row["first_published_at"],
                location=row["location_id"],
                month=report.month,
                zone=report.zone,
                basis=report.inputs.basis,
                engine=report.engine,
                imported=report.imported,
                totals=report.totals,
                warnings=report.warnings,
            )
            result = compare(
                v.preview, v.target_month, v.created_at, actual, report.inputs, report.normalized
            )
        return ReviewPage(
            version_id=v.id,
            current=current,
            current_sequence=rows[0]["sequence"] if rows else None,
            draft=rows[0]["draft"] if rows else None,
            history=history,
            outcome=result,
            selected=selected,
        )

    def review(self, data: Answer, key: UUID) -> Entry:
        if replay := self.replay("review", key, data.model_dump(), Entry):
            return replay
        page = self.outcome(self.version(None, data.version_id), history_limit=True)
        result = page.outcome
        if not result or page.current != data.revision_id:
            raise Problem(
                409,
                "The target statement changed. Reload and inspect the new revision before reviewing.",
            )
        if result.blocked:
            raise Problem(409, result.blocked)
        row = self.db.one(
            """INSERT INTO outcome_reviews(business_id,version_id,revision_id,author,status,snapshot)
          VALUES(:b,:version_id,:revision_id,:s,:status,cast(:snapshot as jsonb)) RETURNING id,reviewed_at""",
            **data.model_dump(),
            snapshot=result.model_dump_json(),
        )
        entry = Entry(
            **data.model_dump(), **row, engine=result.engine, sequence=result.actual.sequence
        )
        self.db.audit("review", entry.id)
        return self.record("review", key, data.model_dump(), entry.id, entry)

    def close(self, business: UUID, data: Confirmation, key: UUID) -> Receipt:
        receipt = self.db.one(
            "SELECT close_owner(:business,:key,:name,gen_random_uuid()) receipt",
            business=business,
            key=key,
            name=data.name,
        )["receipt"]
        if not receipt:
            raise Problem(404, "Restaurant unavailable or confirmation did not match.")
        return Receipt(receipt=receipt)
