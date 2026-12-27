import hashlib
from typing import Any
from uuid import UUID, uuid4

from margin.application.contracts import (
    Business,
    Create,
    Created,
    Draft,
    Mapping,
    Overview,
    Period,
    Publish,
    Published,
    Report,
    Rules,
    Settings,
    Setup,
    Trend,
)
from margin.application.errors import Problem
from margin.application.gateway import Gateway, Row, encode
from margin.domain.statements import ENGINE, Bridge, Inputs, Line, Model, Review, compare, review


def match(tag: str | None, version: int) -> None:
    if tag != f'"{version}"':
        raise Problem(412, "This changed in another session. Reload before saving.")


def header(data: Inputs, **extra: Any) -> str:
    return encode(dict(schema=1, data=data.model_dump(exclude={"lines"}), **extra))


def digest(value: object) -> str:
    return hashlib.sha256(encode(value).encode()).hexdigest()


class Service:
    def __init__(self, db: Gateway):
        self.db = db

    def replay[T: Model](
        self, operation: str, key: UUID, payload: object, model: type[T]
    ) -> T | None:
        self.db.run("SELECT expire_keys()")
        rows = self.db.rows(
            """SELECT request_hash,response FROM write_receipts WHERE business_id=:b
            AND actor=:s AND operation=:op AND key=:key""",
            op=operation,
            key=key,
        )
        if not rows:
            return None
        if rows[0]["request_hash"] != digest(payload):
            raise Problem(409, "This request key was already used for different input.")
        return model.model_validate(rows[0]["response"])

    def record[T: Model](
        self, operation: str, key: UUID, payload: object, id: UUID, result: T
    ) -> T:
        self.db.run(
            """INSERT INTO write_receipts(business_id,actor,operation,key,request_hash,result_id,response)
            VALUES(:b,:s,:op,:key,:hash,:id,cast(:response as jsonb))""",
            op=operation,
            key=key,
            hash=digest(payload),
            id=id,
            response=result.model_dump_json(),
        )
        return result

    def business(self) -> Business:
        return Business.model_validate(
            self.db.one(
                "SELECT business_id id,name,zone,basis,version FROM businesses WHERE business_id=:b"
            )
        )

    def me(self) -> Business | None:
        rows = self.db.rows("SELECT business_id FROM memberships WHERE subject=:s AND active")
        if not rows:
            return None
        self.db.authorize(rows[0]["business_id"])
        return self.business()

    def setup(self, data: Setup, key: UUID) -> Business:
        if self.db.rows("SELECT 1 FROM memberships WHERE subject=:s AND NOT active"):
            raise Problem(404, "Resource unavailable.")
        id = self.db.one("SELECT create_business(:name,:zone,:basis) id", **data.model_dump())["id"]
        self.db.authorize(id, True)
        payload = data.model_dump()
        if replay := self.replay("setup", key, payload, Business):
            return replay
        business = self.business()
        if any(getattr(business, k) != v for k, v in payload.items()):
            raise Problem(409, "A restaurant already exists. Reload to continue.")
        self.db.audit("setup", id)
        return self.record("setup", key, payload, id, business)

    def mappings(self) -> dict[str, Mapping]:
        rows = self.db.rows("""SELECT DISTINCT ON (a.account_key) m.id,a.account_key key,m.label,m.category,m.version,m.convention
        FROM accounts a JOIN mapping_versions m ON a.business_id=m.business_id AND m.account_id=a.id
        WHERE a.business_id=:b ORDER BY a.account_key,m.version DESC""")
        return {r["key"]: Mapping.model_validate(r) for r in rows}

    def settings(self) -> Settings:
        return Settings(business=self.business(), mappings=list(self.mappings().values()))

    def change(self, data: Setup, tag: str | None) -> Settings:
        old = self.business()
        match(tag, old.version)
        self.db.run(
            "UPDATE businesses SET name=:name,zone=:zone,basis=:basis,version=version+1 WHERE business_id=:b",
            **data.model_dump(),
        )
        self.db.run(
            "UPDATE locations SET name=:name,zone=:zone WHERE business_id=:b",
            name=data.name,
            zone=data.zone,
        )
        self.db.audit("settings", old.id)
        return self.settings()

    def rules(self) -> Rules:
        v = self.db.one("SELECT rules_version FROM businesses WHERE business_id=:b")[
            "rules_version"
        ]
        rows = self.db.rows(
            """SELECT id,account_key key,label,category,cast(cents as text) cents,
           to_char(starts,'YYYY-MM') starts,to_char(ends,'YYYY-MM') ends
           FROM recurring_rules WHERE business_id=:b AND version=:v ORDER BY starts,label,id""",
            v=v,
        )
        return Rules.model_validate({"version": v, "items": rows})

    def set_rules(self, data: Rules, tag: str | None) -> Rules:
        version = self.rules().version
        match(tag, version)
        match(f'"{data.version}"', version)
        self.db.run("UPDATE businesses SET rules_version=rules_version+1 WHERE business_id=:b")
        for rule in data.items:
            self.db.run(
                """INSERT INTO recurring_rules(business_id,id,version,account_key,label,category,cents,starts,ends)
              VALUES(:b,:id,:v,:key,:label,:category,:cents,:start,:end)""",
                v=version + 1,
                start=rule.starts + "-01",
                end=rule.ends + "-01" if rule.ends else None,
                **rule.model_dump(exclude={"starts", "ends"}),
            )
        self.db.audit("rules", self.business().id)
        return self.rules()

    def check(self, data: Inputs, imported: bool, month: str) -> Review:
        extra: dict[int, list[str]] = {}
        if imported:
            rules = [
                r
                for r in self.rules().items
                if r.starts <= month and (not r.ends or month <= r.ends)
            ]
            mappings = self.mappings()
            for i, x in enumerate(data.lines):
                flags = []
                if x.origin == "csv" and x.source_key != x.key:
                    flags.append("Key changed")
                if x.key in mappings:
                    m = mappings[x.key]
                    if m.label != x.label:
                        flags.append("Label changed")
                    if m.category != x.category or m.convention != data.convention:
                        flags.append("Mapping changed")
                if any(
                    (r.key and r.key in (x.key, x.source_key))
                    or x.label.casefold() == r.label.casefold()
                    for r in rules
                ):
                    flags.append("Recurring match · check counted once")
                if flags:
                    extra[i] = flags
        return review(data, imported, extra)

    def draft_row(self, id: UUID) -> Row:
        return self.db.one(
            """SELECT d.*,greatest(d.updated_at+interval '30 days',d.grace_until) expires_at,to_char(p.month,'YYYY-MM') AS month,p.current_revision_id,p.lock_version
         FROM drafts d JOIN periods p ON p.business_id=d.business_id AND p.id=d.period_id
         WHERE d.business_id=:b AND d.id=:id""",
            id=id,
        )

    def difference(self, data: Inputs, result: Review, base: UUID | None) -> Bridge | None:
        if not base:
            return None
        old = self.report(base)
        return compare(result.totals, old.totals, data.lines, old.inputs.lines)

    def draft(self, id: UUID) -> Draft:
        row = self.draft_row(id)
        return self._review_draft(row, self.db.inputs(row))

    def _review_draft(self, row: Row, data: Inputs) -> Draft:
        imported = bool(row["source_hash"])
        checked = self.check(data, imported, row["month"])
        return Draft(
            id=row["id"],
            expires_at=row["expires_at"],
            month=row["month"],
            version=row["version"],
            base=row["base_revision_id"],
            imported=imported,
            inputs=data,
            review=checked,
            delta=self.difference(data, checked, row["base_revision_id"]),
        )

    def create(
        self,
        data: Create,
        key: UUID,
        file_hash: str | None = None,
        replace: UUID | None = None,
        tag: str | None = None,
        columns: dict[str, str] | None = None,
    ) -> Created:
        payload = [data.model_dump(), file_hash, replace, tag, columns]
        if replay := self.replay("draft", key, payload, Created):
            return replay
        date = data.month + "-01"
        self.db.run(
            """INSERT INTO periods(business_id,location_id,month) SELECT :b,id,:month FROM locations
           WHERE business_id=:b ON CONFLICT DO NOTHING""",
            month=date,
        )
        p = self.db.one(
            "SELECT * FROM periods WHERE business_id=:b AND month=:month FOR UPDATE", month=date
        )
        existing = self.db.rows(
            "SELECT * FROM drafts WHERE business_id=:b AND period_id=:p", p=p["id"]
        )
        if file_hash:
            if existing and existing[0]["source_hash"] == file_hash:
                id = existing[0]["id"]
                return self.record(
                    "draft", key, payload, id, Created(draft=self.draft(id), repeated=True)
                )
            duplicates = self.db.rows(
                """SELECT id FROM revisions WHERE business_id=:b AND period_id=:p
                AND source_hash=:h ORDER BY sequence DESC""",
                p=p["id"],
                h=file_hash,
            )
            if duplicates:
                id = duplicates[0]["id"]
                return self.record(
                    "draft", key, payload, id, Created(duplicate_revision=id, repeated=True)
                )
        if p["current_revision_id"] != data.base:
            raise Problem(409, "Published baseline changed. Open the current statement.")
        if replace and not existing:
            raise Problem(412, "Draft is no longer available.")
        if existing:
            if not file_hash or replace != existing[0]["id"]:
                raise Problem(409, "A draft exists. Resume or explicitly replace it.")
            match(tag, existing[0]["version"])
            self.db.remove(existing[0]["id"])
        inputs = data.inputs
        if file_hash:
            mapped = []
            mappings = self.mappings()
            for x in inputs.lines:
                m = mappings.get(x.key)
                if (
                    m
                    and m.label == x.label
                    and m.convention == inputs.convention
                    and x.category in (None, m.category)
                ):
                    x = x.model_copy(update={"category": m.category, "mapping_id": m.id})
                mapped.append(x)
            inputs = inputs.model_copy(update={"lines": mapped})
        elif data.base:
            prior = self.report(data.base)
            file_hash = self.db.one(
                "SELECT source_hash FROM revisions WHERE business_id=:b AND id=:id", id=data.base
            )["source_hash"]
            inputs = prior.inputs.model_copy(update={"attested": False})
        else:
            self.validate_lines([], inputs.lines, False)
            rules = self.rules()
            additions = [
                Line(
                    key=r.key,
                    label=r.label,
                    category=r.category,
                    source=r.cents,
                    origin="rule",
                    rule_id=r.id,
                    rule_version=rules.version,
                )
                for r in rules.items
                if r.starts <= data.month and (not r.ends or data.month <= r.ends)
            ]
            if len(inputs.lines) + len(additions) > 2200:
                raise Problem(422, "Too many lines with recurring rules.")
            inputs = inputs.model_copy(update={"lines": inputs.lines + additions})
        id = uuid4()
        self.db.run(
            """INSERT INTO drafts(business_id,id,period_id,base_revision_id,source_hash,inputs)
          VALUES(:b,:id,:p,:base,:hash,cast(:data as jsonb))""",
            id=id,
            p=p["id"],
            base=data.base,
            hash=file_hash,
            data=header(inputs),
        )
        self.db.write_lines(id, inputs)
        self.db.audit("replace" if replace else "draft", id, replace)
        return self.record("draft", key, payload, id, Created(draft=self.draft(id)))

    @staticmethod
    def validate_lines(old: list[Line], lines: list[Line], imported: bool) -> None:
        source = [x for x in old if x.origin == "csv"]
        supplied = [x for x in lines if x.origin == "csv"]
        if len(source) != len(supplied) or any(
            (x.row, x.label, x.source, x.mapping_id, x.source_key)
            != (y.row, y.label, y.source, y.mapping_id, y.source_key)
            for x, y in zip(source, supplied, strict=True)
        ):
            raise Problem(422, "Keep original CSV rows. Exclude or adjust them instead.")
        rules = {(x.rule_id, x.rule_version) for x in old if x.origin == "rule"}
        for x in lines:
            if (
                x.origin == "rule"
                and not (x.mapping_id or x.row is not None or x.source_key)
                and (x.rule_id, x.rule_version) in rules
            ):
                rules.remove((x.rule_id, x.rule_version))
                continue
            if (
                x.rule_id
                or x.rule_version is not None
                or (x.origin != "csv" and (x.mapping_id or x.source_key or x.row is not None))
                or x.origin not in (("csv", "adjustment") if imported else ("manual",))
            ):
                raise Problem(422, "Invalid line origin.")

    def edit(self, id: UUID, data: Inputs, tag: str | None, preview: bool = False) -> Draft:
        # Only the saved provenance is needed here. Rebuilding the prior
        # preview would read mappings, rules and the correction source twice.
        row = self.draft_row(id)
        match(tag, row["version"])
        imported = bool(row["source_hash"])
        self.validate_lines(self.db.inputs(row).lines, data.lines, imported)
        if preview:
            return self._review_draft(row, data)
        self.db.run(
            """UPDATE drafts SET inputs=cast(:data as jsonb),version=version+1,updated_at=now()
             WHERE business_id=:b AND id=:id""",
            id=id,
            data=header(data),
        )
        self.db.run("DELETE FROM draft_lines WHERE business_id=:b AND parent_id=:id", id=id)
        self.db.write_lines(id, data)
        self.db.audit("save", id)
        return self.draft(id)

    def discard(self, id: UUID, tag: str | None) -> None:
        match(tag, self.draft_row(id)["version"])
        self.db.remove(id)
        self.db.audit("discard", id)

    def save_mappings(self, data: Inputs) -> list[Mapping]:
        existing = self.mappings()
        updates: dict[str, Line] = {}
        for x in data.lines:
            if x.origin != "csv" or not x.included or not x.key:
                continue
            if x.key in updates and (updates[x.key].category, updates[x.key].label) != (
                x.category,
                x.label,
            ):
                raise Problem(
                    422, "Conflicting keys. Use distinct keys or publish without saving mappings."
                )
            updates[x.key] = x
        saved = []
        for k, x in updates.items():
            m = existing.get(k)
            if m and (m.category, m.convention, m.label) == (x.category, data.convention, x.label):
                saved.append(m)
                continue
            self.db.run(
                "INSERT INTO accounts(business_id,account_key) VALUES(:b,:key) ON CONFLICT DO NOTHING",
                key=k,
            )
            new = Mapping.model_validate(
                {
                    "id": uuid4(),
                    "key": k,
                    "label": x.label,
                    "category": x.category,
                    "convention": data.convention,
                    "version": m.version + 1 if m else 1,
                }
            )
            self.db.run(
                """INSERT INTO mapping_versions(business_id,id,account_id,version,label,category,convention)
            SELECT :b,:id,id,:version,:label,:category,:convention FROM accounts WHERE business_id=:b AND account_key=:key""",
                **new.model_dump(),
            )
            self.db.audit("mapping", new.id, m.id if m else None)
            saved.append(new)
        return saved

    def publish(self, id: UUID, body: Publish, key: UUID, tag: str | None) -> Published:
        payload = [id, body.model_dump(), tag]
        if replay := self.replay("publish", key, payload, Published):
            return replay
        row = self.draft_row(id)
        p = self.db.one(
            "SELECT * FROM periods WHERE business_id=:b AND id=:p FOR UPDATE", p=row["period_id"]
        )
        match(tag, row["version"])
        if row["base_revision_id"] != body.base or p["current_revision_id"] != body.base:
            raise Problem(409, "Review the latest published version first.")
        draft = self.draft(id)
        review = draft.review
        if review.errors:
            raise Problem(422, "Complete the review before publishing.", review.errors[:25])
        saved = self.save_mappings(draft.inputs) if body.save_mappings else []
        by_key = {m.key: m.id for m in saved}
        inputs = draft.inputs.model_copy(
            update={
                "lines": [
                    x.model_copy(update={"mapping_id": by_key[x.key]})
                    if x.origin == "csv" and x.key in by_key and x.included
                    else x
                    for x in draft.inputs.lines
                ]
            }
        )
        rid = uuid4()
        self.db.run(
            """INSERT INTO revisions(business_id,id,period_id,sequence,author,replaces_id,engine_version,source_hash,inputs,totals)
            VALUES(:b,:id,:p,:seq,:s,:base,:engine,:hash,cast(:inputs as jsonb),cast(:totals as jsonb))""",
            id=rid,
            p=p["id"],
            seq=p["lock_version"] + 1,
            base=body.base,
            engine=ENGINE,
            hash=row["source_hash"],
            inputs=header(
                inputs,
                zone=self.report(body.base).zone if body.base else self.business().zone,
                location=p["location_id"],
            ),
            totals=review.model_dump_json(),
        )
        self.db.write_lines(rid, inputs, True)
        self.db.run(
            "UPDATE periods SET current_revision_id=:rid,lock_version=lock_version+1 WHERE business_id=:b AND id=:p",
            rid=rid,
            p=p["id"],
        )
        self.db.remove(id)
        self.db.audit("correct" if body.base else "publish", rid, body.base)
        return self.record(
            "publish", key, payload, rid, Published(id=rid, totals=review.totals, saved=saved)
        )

    def periods(self, offset: int, limit: int) -> list[Period]:
        rows = self.db.rows(
            """SELECT to_char(p.month,'YYYY-MM') AS month,p.current_revision_id AS current,
          d.id draft,d.version draft_version,
          CASE WHEN greatest(d.updated_at+interval '30 days',d.grace_until)<=now()+interval '7 days'
          THEN greatest(d.updated_at+interval '30 days',d.grace_until) END draft_expiry,r.engine_version engine,r.inputs->'data'->>'basis' basis,r.inputs->>'zone' zone,r.totals->'totals'->'amounts'->>'profit' profit,
          ARRAY(SELECT h.id FROM revisions h WHERE h.business_id=:b AND h.period_id=p.id ORDER BY sequence DESC) history
          FROM periods p LEFT JOIN drafts d ON d.business_id=p.business_id AND d.period_id=p.id
          LEFT JOIN revisions r ON r.business_id=p.business_id AND r.id=p.current_revision_id
          WHERE p.business_id=:b AND (d.id IS NOT NULL OR p.current_revision_id IS NOT NULL)
          ORDER BY p.month DESC LIMIT :lim OFFSET :offset""",
            lim=limit,
            offset=offset,
        )
        return [Period.model_validate(r) for r in rows]

    def report(self, id: UUID) -> Report:
        r = self.db.one(
            """SELECT r.*,to_char(p.month,'YYYY-MM') AS month FROM revisions r JOIN periods p
           ON p.business_id=r.business_id AND p.id=r.period_id WHERE r.business_id=:b AND r.id=:id""",
            id=id,
        )
        result = Review.model_validate(r["totals"])
        return Report(
            id=id,
            sequence=r["sequence"],
            month=r["month"],
            base=r["replaces_id"],
            engine=r["engine_version"],
            imported=bool(r["source_hash"]),
            inputs=self.db.inputs(r, True),
            zone=r["inputs"]["zone"],
            totals=result.totals,
            normalized=result.normalized,
            warnings=result.warnings,
            gaps=result.gaps,
            source=result.source,
        )

    def overview(self, revision: UUID | None, prior: UUID | None) -> Overview:
        rows = self.db.rows("""SELECT to_char(p.month,'YYYY-MM') AS month,r.id revision,
           r.totals->'totals'->'amounts'->>'profit' profit,r.inputs->'data'->>'basis' basis,r.engine_version engine,r.inputs->'zone' zone
           FROM periods p JOIN revisions r ON r.business_id=p.business_id AND r.id=p.current_revision_id
           WHERE p.business_id=:b ORDER BY p.month DESC""")
        trend = [Trend.model_validate(r) for r in rows]
        new = self.report(revision or trend[0].revision) if revision or trend else None
        if new:
            trend = [
                t
                for t in trend
                if new.inputs.basis != "unknown"
                and t.basis == new.inputs.basis
                and t.zone == new.zone
                and t.engine == new.engine
            ]
        old = self.report(prior) if prior else None
        reason = None
        bridge = None
        if new and old:
            if new.month == old.month:
                reason = "Select two different months."
            elif "unknown" in (new.inputs.basis, old.inputs.basis):
                reason = "Confirm both reporting bases before comparing."
            elif new.inputs.basis != old.inputs.basis:
                reason = "Cash and accrual statements cannot be compared."
            elif new.zone != old.zone:
                reason = "Reporting time zones differ."
            elif new.engine != old.engine:
                reason = "Calculation versions differ."
            else:
                bridge = compare(new.totals, old.totals, new.inputs.lines, old.inputs.lines)
        return Overview(report=new, prior=old, reason=reason, bridge=bridge, trend=trend)
