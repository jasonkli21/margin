"""Effective-dated theoretical costs. Price books never mutate saved results."""

from datetime import date
from decimal import Decimal as D
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from .forecast import Closed, Name, Rate, cents
from .statements import Cents, Model, Month

type Quantity = Annotated[str, Field(pattern=r"^[0-9]{1,8}(\.[0-9]{1,6})?$")]
type Unit = Literal["kg", "g", "lb", "oz", "l", "ml", "each"]
UNITS = {
    "kg": ("mass", D(1000)),
    "g": ("mass", D(1)),
    "lb": ("mass", D("453.59237")),
    "oz": ("mass", D("28.349523125")),
    "l": ("volume", D(1000)),
    "ml": ("volume", D(1)),
    "each": ("count", D(1)),
}


class Pack(Model):
    ingredient: Name
    product: Name
    supplier: Name
    effective: date
    packs: Quantity
    size: Quantity
    unit: Unit
    cost: Cents
    usable_percent: Rate


class Ingredient(Pack):
    kind: Literal["ingredient"]
    portions: Quantity


class ComponentUse(Model):
    ingredient: Name
    amount: Quantity
    unit: Unit
    # Explicit, ingredient-specific base purchased units per recipe unit.
    conversion: Quantity | None = None


class Recipe(Model):
    kind: Literal["recipe"]
    name: Name
    effective: date
    price: Cents
    portions: Quantity
    packaging: Cents = "0"
    ingredients: list[ComponentUse] = Field(min_length=1, max_length=50)


class CostLine(Model):
    ingredient: str
    source: UUID | None
    pack: Pack | None
    unit_cents: str | None
    batch_cents: str | None


class Dish(Model):
    kind: Literal["dish"] = "dish"
    engine: str = "recipe-1.0.0"
    name: str
    price: str
    lines: list[CostLine]
    food: str | None
    packaging: str
    food_percent: str | None
    contribution: str | None


class Impact(Model):
    recipe: UUID
    before: Dish
    after: Dish
    change: str | None
    period_change: str | None


class Repriced(Model):
    kind: Literal["prices"] = "prices"
    engine: str = "price-1.0.0"
    prices: list[Pack]
    impacts: list[Impact]
    payable: str | None = None


class Sale(Model):
    source_id: Name | None = None
    item: Name
    recipe: Name | None = None
    day: date
    quantity: Quantity
    returned: Quantity = "0"
    refunds: Cents = "0"
    discounts: Cents = "0"
    net: Cents | None = None


class Mix(Model):
    kind: Literal["mix"]
    name: Name
    month: Month
    sales: list[Sale] = Field(min_length=1, max_length=500)
    comparable: bool = False


class MixLine(Model):
    item: str
    quantity: str
    recipe_id: UUID | None
    sources: list[UUID]
    estimated: bool
    revenue: str | None
    food: str | None
    packaging: str | None
    contribution: str | None


class MixReport(Model):
    kind: Literal["sales"] = "sales"
    engine: str = "mix-1.0.0"
    rows: list[MixLine]
    by_item: dict[str, str | None]
    covered: str
    quantity: str
    food: str
    contribution: str | None
    recorded: Closed | None
    difference: str | None


type Book = list[tuple[UUID, Pack]]
type Recipes = list[tuple[UUID, Recipe]]


def pack_rate(p: Pack) -> D:
    if (
        min(D(p.size), D(p.packs), D(p.usable_percent)) <= 0
        or D(p.usable_percent) > 100
        or int(p.cost) < 0
    ):
        raise ValueError(
            "Enter positive pack quantities, 0–100% usable yield above zero and a nonnegative cost."
        )
    return D(p.cost) * 100 / (D(p.packs) * D(p.size) * UNITS[p.unit][1] * D(p.usable_percent))


def applicable[T: (Recipe, Pack)](
    items: list[tuple[UUID, T]], at: date
) -> dict[str, tuple[UUID, T]]:
    # Inputs ordered by receipt sequence. Last receipt wins on equal dates.
    result: dict[str, tuple[UUID, T]] = {}
    for ref, r in items:
        key = (r.name if isinstance(r, Recipe) else r.ingredient).casefold()
        if r.effective <= at and (key not in result or result[key][1].effective <= r.effective):
            result[key] = (ref, r)
    return result


def cost(recipe: Recipe, prices: dict[str, tuple[UUID, Pack]]) -> tuple[Dish, D | None, D]:
    portions = D(recipe.portions)
    if portions <= 0 or min(int(recipe.price), int(recipe.packaging)) < 0:
        raise ValueError("Supply positive portions and nonnegative price and packaging.")
    lines = []
    total = D(0)
    missing = False
    for use in recipe.ingredients:
        if D(use.amount) <= 0:
            raise ValueError("Ingredient quantities must be positive.")
        entry = prices.get(use.ingredient.casefold())
        if not entry:
            missing = True
            lines.append(
                CostLine(
                    ingredient=use.ingredient,
                    source=None,
                    pack=None,
                    unit_cents=None,
                    batch_cents=None,
                )
            )
            continue
        ref, p = entry
        dim, factor = UNITS[use.unit]
        if dim != UNITS[p.unit][0]:
            if not use.conversion or D(use.conversion) <= 0:
                raise ValueError("Supply a positive ingredient conversion for incompatible units.")
            factor = D(use.conversion)
        rate = pack_rate(p) * factor
        line = rate * D(use.amount)
        lines.append(
            CostLine(
                ingredient=use.ingredient,
                source=ref,
                pack=p,
                unit_cents=str(rate),
                batch_cents=str(line),
            )
        )
        total += line
    pack = D(recipe.packaging) / portions
    food = None if missing else total / portions
    price = D(recipe.price)
    return (
        Dish(
            name=recipe.name,
            price=recipe.price,
            lines=lines,
            food=None if food is None else cents(food),
            packaging=cents(pack),
            food_percent=str(food * 100 / price) if price > 0 and food is not None else None,
            contribution=None
            if missing
            else str(int(price) - int(cents(total / portions)) - int(cents(pack))),
        ),
        food,
        pack,
    )


def reprice(
    prices: list[Pack],
    book: Book,
    recipes: Recipes,
    at: date,
    portions: str,
    ref: UUID,
    payable: str | None = None,
    previous: UUID | None = None,
) -> Repriced:
    if D(portions) <= 0:
        raise ValueError("Enter a positive quantity for the contribution comparison.")
    keys = {p.ingredient.casefold() for p in prices}
    if len(keys) != len(prices):
        raise ValueError("Use one approved pack price per ingredient.")
    for p in prices:
        pack_rate(p)
    old = applicable(book, at)
    # A corrected invoice replaces all its old lines, including dropped mappings.
    if previous:
        keys.update(p.ingredient.casefold() for source, p in book if source == previous)
    new = applicable(
        [(source, p) for source, p in book if source != previous] + [(ref, p) for p in prices], at
    )
    changes: list[Impact] = []
    for rid, r in applicable(recipes, at).values():
        if not any(i.ingredient.casefold() in keys for i in r.ingredients):
            continue
        a, x, _ = cost(r, old)
        b, y, _ = cost(r, new)
        delta = None if x is None or y is None else x - y
        if len(changes) >= 100:
            raise ValueError("Limit each price review to 100 affected recipes.")
        changes.append(
            Impact(
                recipe=rid,
                before=a,
                after=b,
                change=None if delta is None else cents(delta),
                period_change=None if delta is None else cents(delta * D(portions)),
            )
        )
    return Repriced(prices=prices, impacts=changes, payable=payable)


def sales_mix(batch: Mix, book: Book, recipes: Recipes, actual: Closed | None) -> MixReport:
    rows = []
    mapped: dict[str, str | None] = {}
    quantity = covered = food = pack = D(0)
    contribution = 0
    complete = True
    ids = [s.source_id for s in batch.sales if s.source_id]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate provider line. Review the original batch.")
    for sale in batch.sales:
        if (
            sale.day.isoformat()[:7] != batch.month
            or (D(sale.returned) > D(sale.quantity) and sale.net is None)
            or min(int(sale.discounts), int(sale.refunds)) < 0
        ):
            raise ValueError(
                "Use dates in the selected month, valid returned quantities and positive refund and discount amounts."
            )
        if mapped.setdefault(sale.item, sale.recipe) != sale.recipe:
            raise ValueError("Map each item ID consistently in the batch.")
        q = D(sale.quantity) - D(sale.returned)
        quantity += q
        entry = applicable(recipes, sale.day).get((sale.recipe or "").casefold())
        net = sale.net
        sources: list[UUID] = []
        item_food = item_pack = effect = None
        if entry:
            _rid, recipe = entry
            dish, f, p = cost(recipe, applicable(book, sale.day))
            sources = [line.source for line in dish.lines if line.source]
            if net is None:
                net = cents(
                    D(recipe.price) * D(sale.quantity) - D(sale.discounts) - D(sale.refunds)
                )
            if f is not None:
                # Cumulative rounding allocates residual cents deterministically in source order.
                item_food = str(int(cents(food + f * q)) - int(cents(food)))
                item_pack = str(int(cents(pack + p * q)) - int(cents(pack)))
                food += f * q
                pack += p * q
                covered += q
                effect = str(int(net) - int(item_food) - int(item_pack))
                contribution += int(effect)
        if effect is None:
            complete = False
        rows.append(
            MixLine(
                item=sale.item,
                quantity=str(q),
                recipe_id=entry[0] if entry else None,
                sources=sources,
                estimated=sale.net is None,
                revenue=net,
                food=item_food,
                packaging=item_pack,
                contribution=effect,
            )
        )
    recorded = (
        actual
        if batch.comparable
        and complete
        and actual
        and all(s.net is not None for s in batch.sales)
        and sum(int(s.net or "0") for s in batch.sales) == int(actual.lines["sales"])
        else None
    )
    totals: dict[str, str | None] = {}
    for row in rows:
        prior = totals.get(row.item, "0")
        totals[row.item] = (
            None
            if prior is None or row.contribution is None
            else str(int(prior) + int(row.contribution))
        )
    return MixReport(
        by_item=totals,
        rows=rows,
        covered=str(covered),
        quantity=str(quantity),
        food=cents(food),
        contribution=str(contribution) if complete else None,
        recorded=recorded,
        difference=str(int(recorded.lines["cogs"]) - int(cents(food))) if recorded else None,
    )


class PriceView(Model):
    source: UUID
    pack: Pack
    per_unit_cents: str


class MenuView(Model):
    as_of: date
    prices: list[PriceView]
    dishes: dict[UUID, Dish]
    unresolved: list[str]


def current_menu(book: Book, recipes: Recipes, at: date) -> MenuView:
    prices = applicable(book, at)
    dishes = {}
    unresolved = []
    for ref, recipe in applicable(recipes, at).values():
        try:
            dishes[ref] = cost(recipe, prices)[0]
        except ValueError:
            unresolved.append(recipe.name)
    return MenuView(
        as_of=at,
        dishes=dishes,
        unresolved=unresolved,
        prices=[
            PriceView(
                source=ref, pack=p, per_unit_cents=format(pack_rate(p) * UNITS[p.unit][1], ".8g")
            )
            for ref, p in prices.values()
        ],
    )
