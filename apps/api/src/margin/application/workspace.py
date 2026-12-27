"""One append-only version protocol across the owner workspaces."""

from datetime import date, datetime
from decimal import localcontext
from typing import Annotated, Literal
from uuid import UUID, uuid5

from pydantic import Field, ValidationError

from margin.domain.cash import Cash, Schedule, schedule
from margin.domain.forecast import (
    Closed,
    Horizon,
    MonthlyPlan,
    Name,
    Tracking,
    actual,
    forecast,
    track,
)
from margin.domain.insights import Insight, liquidity, priority, signals, supplier
from margin.domain.invoice import Invoice, reconcile
from margin.domain.menu import (
    Book,
    Dish,
    Ingredient,
    MenuView,
    Mix,
    MixReport,
    Pack,
    Recipe,
    Recipes,
    Repriced,
    applicable,
    cost,
    current_menu,
    reprice,
    sales_mix,
)
from margin.domain.statements import ENGINE, Model

from .errors import Problem
from .service import Service, digest, match


class CompareMonths(Model):
    kind: Literal["tracking"]
    name: Name
    plans: list[UUID] = Field(min_length=1, max_length=2)
    pins: list[UUID] = Field(default=[], max_length=24)


class Dismiss(Model):
    kind: Literal["dismiss"]
    evidence: str = Field(pattern="^[a-f0-9]{64}$")


type Work = Annotated[
    MonthlyPlan | Cash | Ingredient | Recipe | Mix | Invoice | CompareMonths | Dismiss,
    Field(discriminator="kind"),
]
type Result = Annotated[
    Horizon | Schedule | Dish | Repriced | MixReport | Tracking | InsightResult,
    Field(discriminator="kind"),
]


class InsightResult(Model):
    kind: Literal["observation"] = "observation"
    engine: str = "insights-1.0.1"
    item: Insight


class Summary(Model):
    id: UUID
    title: str
    kind: str
    sequence: int
    created_at: datetime
    current: bool


class Library(Model):
    today: date
    versions: list[Summary]
    published: list[Closed]
    mappings: dict[str, str]


class WorkPreview(Model):
    id: UUID
    title: str
    previous_id: UUID | None
    sequence: int
    zone: str
    preview_hash: str
    fingerprint: str
    inputs: Work
    result: Result
    duplicate: bool = False


class ConfirmWork(Model):
    inputs: Work
    preview_hash: str
    previous_id: UUID | None = None


class Findings(Model):
    stale_cash: UUID | None = None
    items: dict[str, Insight]
    enough: bool


FIELDS = "id,title,sequence,previous_id,zone,preview_hash,fingerprint,inputs,result"


def title_of(p: Work) -> str:
    if isinstance(p, Invoice):
        return p.supplier + " · " + p.number
    if isinstance(p, Ingredient):
        return p.ingredient
    if isinstance(p, Dismiss):
        return p.evidence
    return p.name


class Workspace(Service):
    def today(self) -> date:
        value: date = self.db.one(
            "SELECT (now() AT TIME ZONE zone)::date AS day FROM businesses WHERE business_id=:b"
        )["day"]
        return value

    def closed(self, pins: list[UUID] | None = None) -> list[Closed]:
        rows = self.db.rows(
            """SELECT to_char(p.month,'YYYY-MM') AS month,r.id revision,r.sequence,
            r.inputs->'data'->>'basis' basis,r.inputs->>'zone' zone,r.engine_version engine,
            r.totals->'totals'->'amounts' amounts
            FROM periods p JOIN revisions r ON p.business_id=r.business_id AND r.period_id=p.id
            JOIN businesses b ON b.business_id=p.business_id
            WHERE p.business_id=:b AND p.month <= (now() AT TIME ZONE b.zone)::date
            AND (p.current_revision_id=r.id OR r.id=ANY(:pins))
            ORDER BY p.month DESC,r.sequence DESC LIMIT 1201""",
            pins=pins or [],
        )
        if len(rows) > 1200:
            raise Problem(413, "Statement history exceeds the planning limit.")
        selected = {r["month"]: r["revision"] for r in rows if r["revision"] in (pins or [])}
        if len(selected) != len(pins or []):
            raise Problem(404, "Choose one accessible revision per month.")
        try:
            return [
                Closed(
                    **actual(r["amounts"], r["month"]).model_dump(),
                    revision=r["revision"],
                    sequence=r["sequence"],
                    basis=r["basis"],
                    zone=r["zone"],
                    engine=r["engine"],
                )
                for r in rows
                if selected.get(r["month"], r["revision"]) == r["revision"]
            ]
        except (KeyError, TypeError, ValueError):
            raise Problem(
                409, "Published results do not reconcile. Check statement history before planning."
            ) from None

    def library(self) -> Library:
        rows = self.db.rows("""SELECT id,title,kind,sequence,created_at,
          sequence=max(sequence) OVER (PARTITION BY kind,source_key) AS current
          FROM workspace_versions WHERE business_id=:b AND kind<>'dismiss' ORDER BY ordinal DESC""")
        mappings = self.db.rows("""SELECT DISTINCT ON (sale->>'item') sale->>'item' AS item,sale->>'recipe' AS recipe
            FROM workspace_versions v CROSS JOIN LATERAL jsonb_array_elements(v.inputs->'sales') sale
            WHERE v.business_id=:b AND v.kind='mix' AND NOT EXISTS
            (SELECT FROM workspace_versions n WHERE n.business_id=:b AND n.previous_id=v.id)
            ORDER BY sale->>'item',v.ordinal DESC LIMIT 5000""")
        return Library(
            mappings={row["item"]: row["recipe"] for row in mappings if row["recipe"]},
            today=self.today(),
            versions=[Summary.model_validate(r) for r in rows],
            published=self.closed(),
        )

    def get_work(self, ref: UUID) -> WorkPreview:
        return WorkPreview.model_validate(
            self.db.one(
                f"SELECT {FIELDS} FROM workspace_versions WHERE business_id=:b AND id=:id", id=ref
            )
        )

    def sources(self, ids: set[UUID]) -> dict[UUID, WorkPreview]:
        if not ids:
            return {}
        rows = self.db.rows(
            f"""SELECT {FIELDS} FROM workspace_versions WHERE business_id=:b AND id=ANY(:ids)""",
            ids=list(ids),
        )
        if len(rows) != len(ids):
            raise Problem(404, "Source unavailable.")
        return {r["id"]: WorkPreview.model_validate(r) for r in rows}

    def menu(self, at: date | None) -> MenuView:
        with localcontext() as ctx:
            ctx.prec = 80
            return current_menu(*self.catalog(), at or self.today())

    def catalog(self) -> tuple[Book, Recipes]:
        rows = self.db.rows("""SELECT id,kind,CASE WHEN kind='recipe' THEN inputs ELSE result->'prices' END data
          FROM workspace_versions v WHERE business_id=:b AND kind IN ('recipe','ingredient','invoice')
          AND (kind<>'invoice' OR NOT EXISTS (SELECT FROM workspace_versions newer WHERE newer.business_id=:b
            AND newer.previous_id=v.id AND newer.kind='invoice' AND newer.source_key=v.source_key))
          ORDER BY ordinal LIMIT 2001""")
        if len(rows) > 2000:
            raise Problem(413, "Price and recipe history exceeds the local planning limit.")

        book: Book = []
        recipes: Recipes = []
        for r in rows:
            if r["kind"] == "recipe":
                recipes.append((r["id"], Recipe.model_validate(r["data"])))
            else:
                book.extend((r["id"], Pack.model_validate(p)) for p in r["data"])
        if len(book) > 5000:
            raise Problem(413, "Price book exceeds 5,000 packs.")
        return book, recipes

    def calculate(self, p: Work, ref: UUID, previous: UUID | None, zone: str) -> Result:
        if isinstance(p, Dismiss):
            item = self.findings().items.get(p.evidence)
            if not item:
                raise Problem(409, "The evidence changed. Refresh Overview.")
            return InsightResult(item=item)
        if isinstance(p, (CompareMonths, MonthlyPlan, Mix)):
            history = self.closed(p.pins if isinstance(p, CompareMonths) else [])
            if isinstance(p, CompareMonths):
                plans: dict[str, Horizon] = {}
                bases = set()
                for v in self.sources(set(p.plans)).values():
                    if (
                        not isinstance(v.inputs, MonthlyPlan)
                        or not isinstance(v.result, Horizon)
                        or v.zone != zone
                    ):
                        raise ValueError("Select monthly versions in the current reporting zone.")
                    bases.add(v.inputs.basis)
                    plans[v.inputs.kind] = v.result
                if len(plans) != len(p.plans) or len(bases) != 1:
                    raise ValueError(
                        "Choose at most one forecast and one budget on the same basis."
                    )
                if "budget" in plans:
                    plans = {"budget": plans["budget"], **plans}
                valid = {
                    r.month: r
                    for r in history
                    if r.basis in bases and r.zone == zone and r.engine == ENGINE
                }
                result = track(plans, valid, next(iter(bases)))
                if not set(p.pins) <= {r.revision for r in result.revisions}:
                    raise ValueError("Select compatible revisions inside the comparison period.")
                return result
            if isinstance(p, MonthlyPlan):
                source = self.get_work(p.source) if p.source else None
                if source and (
                    not isinstance(source.inputs, MonthlyPlan)
                    or source.zone != zone
                    or source.inputs.basis != p.basis
                    or not isinstance(source.result, Horizon)
                ):
                    raise ValueError("Use a compatible monthly version.")
                return forecast(
                    p,
                    {
                        r.month: r
                        for r in history
                        if r.zone == zone and r.basis == p.basis and r.engine == ENGINE
                    },
                    source.result if source and isinstance(source.result, Horizon) else None,
                )
            business = self.business()
            reported = next(
                (
                    r
                    for r in history
                    if r.month == p.month
                    and r.zone == zone
                    and r.engine == ENGINE
                    and r.basis == business.basis != "unknown"
                ),
                None,
            )
            return sales_mix(p, *self.catalog(), reported)
        if isinstance(p, Cash):
            ids = {e.invoice for e in p.events if e.invoice}
            # A cash schedule can link 100 invoices. Fetch only the obligation,
            # never hundreds of MiB of unrelated recipe impact snapshots.
            if ids:
                bills = self.db.rows(
                    """SELECT v.id,v.zone,v.result->>'payable' payable,
                    EXISTS (SELECT FROM workspace_versions n WHERE n.business_id=:b
                        AND n.previous_id=v.id) replaced
                    FROM workspace_versions v WHERE v.business_id=:b
                    AND v.kind='invoice' AND v.id=ANY(:ids)""",
                    ids=list(ids),
                )
                if len(bills) != len(ids):
                    raise Problem(404, "Source unavailable.")
                if any(row["replaced"] for row in bills):
                    raise Problem(409, "A bill has been replaced. Select its reviewed version.")
                bill_amounts = {row["id"]: row["payable"] for row in bills if row["zone"] == zone}
                if any(e.invoice and bill_amounts.get(e.invoice) != e.amount for e in p.events):
                    raise ValueError(
                        "Check the reporting zone and outstanding amount against the approved bill."
                    )
            if p.alternative_to:
                base = self.db.one(
                    """SELECT title,zone,inputs->>'start' AS start FROM workspace_versions
                    WHERE business_id=:b AND kind='cash' AND id=:id""",
                    id=p.alternative_to,
                )
                if (
                    base["zone"] != zone
                    or base["start"] != p.start.isoformat()
                    or base["title"].casefold() == p.name.casefold()
                ):
                    raise ValueError(
                        "Name the alternative separately and keep the original start date and zone."
                    )
            refs = {d.forecast for d in p.deposits}
            horizons = {
                k: v.result
                for k, v in self.sources(refs).items()
                if isinstance(v.result, Horizon) and v.inputs.kind == "forecast" and v.zone == zone
            }
            if refs != horizons.keys():
                raise ValueError("Select a sales forecast in the same local time zone.")
            return schedule(p, horizons)
        book, recipes = self.catalog()
        if isinstance(p, Recipe):
            return cost(p, applicable(book, p.effective))[0]
        if isinstance(p, Invoice):
            prices, payable = reconcile(p)
            return reprice(prices, book, recipes, p.issued, p.portions, ref, payable, previous)
        return reprice([p], book, recipes, p.effective, p.portions, ref)

    def work_preview(self, p: Work) -> WorkPreview:
        business = self.business()
        title = title_of(p)
        source = source_key(p)
        last = self.db.rows(
            f"""SELECT {FIELDS} FROM workspace_versions WHERE business_id=:b AND kind=:kind AND source_key=:source ORDER BY sequence DESC LIMIT 1""",
            kind=p.kind,
            source=source,
        )
        fingerprint = digest(p.model_dump(mode="json"))
        if (
            last
            and last[0]["fingerprint"] == fingerprint
            and isinstance(p, (Ingredient, Invoice, Dismiss))
        ):
            return WorkPreview.model_validate(last[0]).model_copy(update={"duplicate": True})
        previous = last[0]["id"] if last else None
        sequence = last[0]["sequence"] + 1 if last else 1
        ref = uuid5(business.id, f"{p.kind}:{source}:{sequence}:{fingerprint}")
        try:
            with localcontext() as ctx:
                ctx.prec = 80
                result = self.calculate(p, ref, previous, business.zone)
        except ValidationError:
            raise Problem(422, "Incompatible source data. Review the selected records.") from None
        except ValueError as exc:
            raise Problem(422, str(exc)) from exc
        if len(result.model_dump_json().encode()) > 2 * 1024 * 1024:
            raise Problem(413, "Use a smaller batch or fewer affected recipes.")
        snapshot = result.model_dump(mode="json")
        code = digest([ref, business.zone, snapshot])
        if (
            last
            and last[0]["fingerprint"] == fingerprint
            and last[0]["result"] == snapshot
            and last[0]["zone"] == business.zone
        ):
            return WorkPreview.model_validate(last[0]).model_copy(update={"duplicate": True})
        return WorkPreview(
            id=ref,
            sequence=sequence,
            previous_id=previous,
            zone=business.zone,
            title=title,
            fingerprint=fingerprint,
            preview_hash=code,
            inputs=p,
            result=result,
        )

    def confirm(self, data: ConfirmWork, key: UUID, tag: str | None) -> WorkPreview:
        payload = [data.model_dump(mode="json"), tag]
        if old := self.replay("workspace", key, payload, WorkPreview):
            return old
        v = self.work_preview(data.inputs)
        match(tag, v.sequence - 1)
        if data.previous_id != v.previous_id or v.preview_hash != data.preview_hash:
            raise Problem(409, "Sources changed. Preview again before saving.")
        if not v.duplicate:
            self.db.run(
                """INSERT INTO workspace_versions
              (business_id,author,id,title,source_key,kind,sequence,previous_id,zone,preview_hash,fingerprint,inputs,result)
              VALUES(:b,:s,:id,:title,:source,:kind,:seq,:prev,:zone,:hash,:fingerprint,cast(:inputs as jsonb),cast(:result as jsonb))""",
                id=v.id,
                title=v.title,
                source=source_key(data.inputs),
                kind=data.inputs.kind,
                seq=v.sequence,
                prev=v.previous_id,
                zone=v.zone,
                hash=v.preview_hash,
                fingerprint=v.fingerprint,
                inputs=data.inputs.model_dump_json(),
                result=v.result.model_dump_json(),
            )
            self.db.audit("workspace_" + data.inputs.kind, v.id, v.previous_id)
        return self.record("workspace", key, payload, v.id, v)

    def findings(self) -> Findings:
        business = self.business()
        today = self.today()
        history = {
            r.month: r
            for r in self.closed()
            if r.zone == business.zone
            and r.basis == business.basis != "unknown"
            and r.engine == ENGINE
        }
        latest = next(iter(history.values()), None)
        # Project only insight evidence, never every historical event or price snapshot.
        hidden = {
            r["evidence"]
            for r in self.db.rows(
                "SELECT inputs->>'evidence' evidence FROM workspace_versions WHERE business_id=:b AND kind='dismiss'"
            )
        }
        items = []
        rows = self.db.rows(
            """SELECT id,result->>'gap' gap,result->>'gap_day' AS breach,
            EXISTS (SELECT FROM jsonb_array_elements(v.inputs->'events') event
                JOIN workspace_versions n ON n.business_id=:b AND n.previous_id=(event->>'invoice')::uuid
                WHERE event->>'invoice' IS NOT NULL) AS stale
            FROM workspace_versions v WHERE business_id=:b AND kind='cash' AND zone=:zone
            AND inputs->>'start'>=:cutoff AND inputs->>'alternative_to' IS NULL
            AND NOT EXISTS (SELECT FROM workspace_versions n WHERE n.business_id=:b AND n.previous_id=v.id)
            ORDER BY ordinal DESC LIMIT 1""",
            zone=business.zone,
            cutoff=date.fromordinal(today.toordinal() - 90).isoformat(),
        )
        stale_cash = rows[0]["id"] if rows and rows[0]["stale"] else None
        if (
            rows
            and not stale_cash
            and (risk := liquidity(rows[0]["id"], rows[0]["gap"], rows[0]["breach"]))
        ):
            items.append(risk)
        if latest:
            from margin.domain.forecast import MonthResult

            targets = self.db.rows(
                """SELECT v.id,m AS planned FROM workspace_versions v
             CROSS JOIN LATERAL jsonb_array_elements(v.result->'months') m
             WHERE v.business_id=:b AND v.kind='budget' AND v.zone=:zone AND v.inputs->>'basis'=:basis
             AND m->>'month'=:month AND NOT EXISTS
             (SELECT FROM workspace_versions n WHERE n.business_id=:b AND n.previous_id=v.id)
             ORDER BY v.ordinal DESC LIMIT 1""",
                month=latest.month,
                basis=latest.basis,
                zone=latest.zone,
            )
            budget = (
                (targets[0]["id"], MonthResult.model_validate(targets[0]["planned"]))
                if targets
                else None
            )
            items.extend(signals(latest, history, budget))
        changes = self.db.rows(
            """WITH active_recipes AS (
              SELECT DISTINCT ON(source_key) id FROM workspace_versions
              WHERE business_id=:b AND kind='recipe' AND inputs->>'effective'<=:today
              ORDER BY source_key,inputs->>'effective' DESC,ordinal DESC
            ), impacts AS (
            SELECT v.id,v.kind,v.ordinal,v.inputs->>'portions' portions,
              coalesce(v.inputs->>'issued',v.inputs->>'effective') AS effective,
              i->>'recipe' recipe,i->'after'->>'name' dish,i->>'period_change' delta
            FROM workspace_versions v CROSS JOIN LATERAL jsonb_array_elements(v.result->'impacts') i
            WHERE v.business_id=:b AND v.kind IN ('invoice','ingredient') AND v.zone=:zone
              AND (v.kind='ingredient' OR NOT EXISTS
                (SELECT FROM workspace_versions n WHERE n.business_id=:b AND n.previous_id=v.id)))
            SELECT DISTINCT ON(recipe) * FROM impacts WHERE effective<=:today AND recipe::uuid IN (SELECT id FROM active_recipes)
            ORDER BY recipe,effective DESC,ordinal DESC""",
            zone=business.zone,
            today=today.isoformat(),
        )
        for row in changes:
            if observation := supplier(
                row["id"],
                UUID(row["recipe"]),
                row["dish"],
                row["portions"],
                row["effective"],
                row["kind"],
                row["delta"],
            ):
                items.append(observation)
        items.sort(key=priority)
        visible = {digest(i.model_dump(mode="json")): i for i in items}
        limit = 2 if stale_cash else 3
        return Findings(
            items=dict([(k, v) for k, v in visible.items() if k not in hidden][:limit]),
            enough=len(history) >= 5,
            stale_cash=stale_cash,
        )


def source_key(p: Work) -> str:
    if isinstance(p, Invoice):
        return digest([p.supplier.casefold(), p.number.casefold()])
    return digest(title_of(p).casefold())
