"""Request-local SQL gateway. All scoped statements bind :b even under RLS."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, RowMapping, text

from margin.application.errors import Problem
from margin.application.gateway import Row
from margin.domain.statements import Inputs, Line, normalize


class Store:
    def __init__(self, conn: Connection, subject: str, request_id: UUID):
        self.conn = conn
        self.subject = subject
        self.request_id = request_id
        self.b: UUID | None = None
        self.run("SELECT set_config('margin.subject',:s,true)")

    def run(self, sql: str, **params: Any) -> None:
        self.conn.execute(text(sql), dict(b=self.b, s=self.subject, **params))

    def iterate(self, sql: str) -> Iterator[Row]:
        with self.conn.execute(
            text(sql), {"b": self.b}, execution_options={"yield_per": 2}
        ) as result:
            yield from result.mappings()

    def rows(self, sql: str, **params: Any) -> list[RowMapping]:
        return list(
            self.conn.execute(text(sql), dict(b=self.b, s=self.subject, **params)).mappings()
        )

    def one(self, sql: str, **params: Any) -> RowMapping:
        rows = self.rows(sql, **params)
        if not rows:
            raise Problem(404, "Resource unavailable.")
        return rows[0]

    def authorize(self, business_id: UUID, write: bool = False) -> None:
        self.one(
            "SELECT 1 FROM memberships WHERE subject=:s AND business_id=:target AND active AND role='owner'",
            target=business_id,
        )
        self.b = business_id
        self.run("SELECT set_config('margin.business',cast(:b as text),true)")
        # Serialize owner commands before reading baselines or checking receipts.
        if write:
            self.one("SELECT 1 FROM businesses WHERE business_id=:b FOR UPDATE")
            self.one("SELECT 1 FROM memberships WHERE business_id=:b AND subject=:s AND active")

    def audit(self, action: str, ref: UUID, previous: UUID | None = None) -> None:
        self.run(
            """INSERT INTO audit_events(business_id,actor,action,object_id,previous_id,request_id)
                 VALUES(:b,:s,:action,:ref,:prev,:rid)""",
            action=action,
            ref=ref,
            prev=previous,
            rid=self.request_id,
        )

        event = {
            "setup": "setup_started",
            "draft": "preview_ready",
            "replace": "preview_ready",
            "publish": "published",
            "correct": "published",
            "decision": "scenario_saved",
            "rebase": "scenario_saved",
            "review": "outcome_reviewed",
        }.get(action)
        if event:
            self.run(
                "INSERT INTO pilot_events(business_id,event,ref) VALUES(:b,:event,:ref) ON CONFLICT DO NOTHING",
                event=event,
                ref=ref,
            )

    def inputs(self, row: Row, published: bool = False) -> Inputs:
        table = "statement_lines" if published else "draft_lines"
        lines = [
            Line.model_validate(r["details"])
            for r in self.rows(
                f"SELECT details FROM {table} WHERE business_id=:b AND parent_id=:id ORDER BY position",
                id=row["id"],
            )
        ]
        return Inputs(**row["inputs"]["data"], lines=lines)

    def write_lines(self, parent: UUID, data: Inputs, published: bool = False) -> None:
        table = "statement_lines" if published else "draft_lines"
        if data.lines:
            self.conn.execute(
                text(f"""INSERT INTO {table}(business_id,parent_id,position,source_cents,cents,
               mapping_id,rule_id,rule_version,details) VALUES(:b,:id,:i,:source,:amount,:mapping,:rule,:version,cast(:details as jsonb))"""),
                [
                    {
                        "b": self.b,
                        "id": parent,
                        "i": i,
                        "source": x.source,
                        "amount": normalize(x, data.convention),
                        "mapping": x.mapping_id,
                        "rule": x.rule_id,
                        "version": x.rule_version,
                        "details": x.model_dump_json(),
                    }
                    for i, x in enumerate(data.lines)
                ],
            )

    def remove(self, id: UUID) -> None:
        self.run("DELETE FROM draft_lines WHERE business_id=:b AND parent_id=:id", id=id)
        self.run("DELETE FROM drafts WHERE business_id=:b AND id=:id", id=id)
