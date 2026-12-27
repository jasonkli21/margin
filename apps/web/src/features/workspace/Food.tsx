import { money, percent } from "../../ui";
import { type Schema } from "../../api/client";
import {
  Field,
  Pick,
  Rows,
  Check,
  units,
  type FormProps,
  type Version,
} from "./fields";

export function Ingredient({ p, set }: FormProps<Schema["Ingredient"]>) {
  return (
    <>
      <div className="gridform">
        <Field
          label="Ingredient"
          value={p.ingredient}
          list="ingredients"
          on={(ingredient) => set({ ...p, ingredient })}
        />
        <Field
          label="Supplier"
          value={p.supplier}
          on={(supplier) => set({ ...p, supplier })}
        />
        <Field
          label="Product"
          value={p.product}
          on={(product) => set({ ...p, product })}
        />
        <Field
          label="Effective date"
          type="date"
          value={p.effective}
          on={(effective) => set({ ...p, effective })}
        />
        <Field
          label="Packs"
          type="decimal"
          value={p.packs}
          on={(packs) => set({ ...p, packs })}
        />
        <Field
          label="Size per pack"
          type="decimal"
          value={p.size}
          on={(size) => set({ ...p, size })}
        />
        <Pick
          label="Unit"
          value={p.unit}
          options={units}
          on={(unit) => set({ ...p, unit })}
        />
        <Field
          label="Total pack cost"
          type="money"
          value={p.cost}
          on={(cost) => set({ ...p, cost })}
        />
        <Field
          label="Usable yield (%)"
          type="decimal"
          value={p.usable_percent}
          on={(usable_percent) => set({ ...p, usable_percent })}
        />
        <Field
          label="Servings to compare"
          type="decimal"
          value={p.portions}
          on={(portions) => set({ ...p, portions })}
        />
      </div>
      <small>
        Use the same ingredient name across suppliers. The latest applicable
        price wins, with the most recently reviewed change breaking ties.
      </small>
    </>
  );
}

export function Recipe({ p, set }: FormProps<Schema["Recipe"]>) {
  return (
    <>
      <div className="gridform">
        <Field
          label="Dish name"
          value={p.name}
          on={(name) => set({ ...p, name })}
        />
        <Field
          label="Effective date"
          type="date"
          value={p.effective}
          on={(effective) => set({ ...p, effective })}
        />
        <Field
          label="Sellable portions"
          type="decimal"
          value={p.portions}
          on={(portions) => set({ ...p, portions })}
        />
        <Field
          label="Net price per serving"
          type="money"
          value={p.price}
          on={(price) => set({ ...p, price })}
        />
        <Field
          label="Batch packaging"
          type="money"
          value={p.packaging}
          on={(packaging) => set({ ...p, packaging })}
        />
      </div>
      <small>
        Use ready-to-cook quantities for the full batch. Usable yield is applied
        at purchase only.
      </small>
      <Rows<Schema["ComponentUse"]>
        items={p.ingredients}
        title="Ingredient"
        add={{ ingredient: "", amount: "", unit: "g" }}
        on={(ingredients) => set({ ...p, ingredients })}
      >
        {(item, patch) => (
          <>
            <div className="gridform">
              <Field
                label="Ingredient"
                list="ingredients"
                value={item.ingredient}
                on={(ingredient) => patch({ ingredient, conversion: null })}
              />
              <Field
                label="Batch quantity"
                type="decimal"
                value={item.amount}
                on={(amount) => patch({ amount })}
              />
              <Pick
                label="Unit"
                value={item.unit}
                options={units}
                on={(unit) => patch({ unit, conversion: null })}
              />
            </div>
            <details open={!!item.conversion}>
              <summary>Convert between weight, volume or count</summary>
              <Field
                label={"Purchased g, ml or each per " + item.unit}
                value={item.conversion}
                type="decimal"
                on={(v) => patch({ conversion: v || null })}
              />
            </details>
          </>
        )}
      </Rows>
    </>
  );
}

export function Mix({ p, set, lib }: FormProps<Schema["Mix"]>) {
  const dishes = Object.fromEntries(
    lib.versions
      .filter((r) => r.kind === "recipe" && r.current)
      .map((v) => [v.title, v.title]),
  );
  return (
    <>
      <div className="gridform">
        <Field
          label="Batch name"
          value={p.name}
          on={(name) => set({ ...p, name })}
        />
        <Field
          label="Sales month"
          type="month"
          value={p.month}
          on={(month) => set({ ...p, month, comparable: false })}
        />
      </div>
      <small>
        Use stable item IDs. Observed net sales already include refunds and
        discounts. Leave net sales blank for a list-price estimate. Returned
        portions reverse theoretical cost.
      </small>
      <Rows<Schema["Sale"]>
        items={p.sales}
        title="Sale"
        add={{
          day: p.month + "-01",
          item: "",
          quantity: "",
          returned: "0",
          refunds: "0",
          discounts: "0",
        }}
        on={(sales) => set({ ...p, sales, comparable: false })}
      >
        {(s, patch) => (
          <div className="gridform">
            <Field
              label="Item ID"
              value={s.item}
              on={(item) => patch({ item, recipe: null })}
            />
            <Pick
              label="Recipe for this ID"
              value={s.recipe ?? ""}
              options={{ "": "Unmapped", ...dishes }}
              on={(v) =>
                set({
                  ...p,
                  comparable: false,
                  sales: p.sales.map((x) =>
                    x.item === s.item ? { ...x, recipe: v || null } : x,
                  ),
                })
              }
            />
            <Field
              label="Sale date"
              type="date"
              value={s.day}
              on={(day) => patch({ day })}
            />
            <Field
              label="Sold"
              type="decimal"
              value={s.quantity}
              on={(quantity) => patch({ quantity })}
            />
            <Field
              label="Returned"
              type="decimal"
              value={s.returned}
              on={(returned) => patch({ returned })}
            />
            <Field
              label="Refunds"
              type="money"
              value={s.refunds}
              on={(refunds) => patch({ refunds })}
            />
            <Field
              label="Discounts"
              type="money"
              value={s.discounts}
              on={(discounts) => patch({ discounts })}
            />
            <Field
              label="Observed net sales"
              type="money"
              value={s.net}
              on={(net) => patch({ net: net || null })}
            />
          </div>
        )}
      </Rows>
      <Check
        value={p.comparable}
        on={(comparable) => set({ ...p, comparable })}
      >
        Full month, matching reporting basis and ingredient-only COGS scope
      </Check>
    </>
  );
}

export function FoodReport({
  v,
  superseded,
}: {
  v: Version;
  superseded?: boolean;
}) {
  const r = v.result;
  if (r.kind === "dish")
    return (
      <>
        <h2>
          {r.food === null
            ? "Incomplete · missing price"
            : money(r.contribution) + " contribution per serving"}
        </h2>
        <small>
          Net price {money(r.price)} · Ingredients {money(r.food)} (
          {percent(r.food_percent)}) · Packaging {money(r.packaging)}.
          Contribution excludes overhead and labor.
        </small>
        {r.lines.map((x, i) => (
          <div key={i} className="entry">
            <b>{x.ingredient}</b>
            {x.pack ? (
              <>
                <small>
                  {x.pack.supplier} · {x.pack.effective} · {money(x.pack.cost)}{" "}
                  for {x.pack.packs} × {x.pack.size} {x.pack.unit} ·{" "}
                  {x.pack.usable_percent}% usable
                </small>
                <small>
                  {x.unit_cents}¢ per recipe unit · {x.batch_cents}¢ per batch
                </small>
              </>
            ) : (
              <strong> · Price missing</strong>
            )}
          </div>
        ))}
      </>
    );
  if (r.kind === "prices")
    return (
      <>
        <h2>
          {r.prices.length} ingredient price{r.prices.length === 1 ? "" : "s"} ·{" "}
          {r.impacts.length} affected dishes
        </h2>
        {v.inputs.kind === "invoice" && (
          <strong>
            Reconciled {money(v.inputs.total)} ·{" "}
            {superseded
              ? "Earlier invoice · check the latest version for payment status"
              : r.payable
                ? "Available in Cash"
                : "No linked obligation"}
          </strong>
        )}
        {r.prices.map((x) => (
          <div key={x.ingredient}>
            {x.ingredient} · {money(x.cost)} for {x.packs} × {x.size} {x.unit} ·{" "}
            {x.usable_percent}% usable
          </div>
        ))}
        {r.impacts.map((x) => (
          <div className="entry" key={x.recipe}>
            <h3>{x.after.name}</h3>
            <p>
              Ingredients {money(x.before.food)} → {money(x.after.food)} per
              serving
            </p>
            <strong>
              Contribution {money(x.change, true)} per serving ·{" "}
              {money(x.period_change, true)} at selected volume
            </strong>
            {(v.inputs.kind === "invoice" ||
              v.inputs.kind === "ingredient") && (
              <small>
                {v.inputs.portions} servings · The period change uses unrounded
                costs.
              </small>
            )}
            {!x.change && (
              <small>Comparison needs both prices and a complete recipe.</small>
            )}
          </div>
        ))}
      </>
    );
  if (r.kind === "sales")
    return (
      <>
        <h2>
          {r.covered} of {r.quantity} net portions costed
        </h2>
        <p>
          {r.contribution === null && (
            <strong>
              Incomplete coverage · check unmapped items and missing costs.{" "}
            </strong>
          )}
          Covered ingredients {money(r.food)} · Contribution{" "}
          {money(r.contribution)} before overhead
        </p>
        <h3>Contribution by item</h3>
        {Object.entries(r.by_item)
          .sort(([, a], [, b]) =>
            a === b
              ? 0
              : a === null
                ? 1
                : b === null
                  ? -1
                  : BigInt(a) > BigInt(b)
                    ? -1
                    : 1,
          )
          .map(([id, value]) => (
            <div className="spread" key={id}>
              <strong>{id}</strong>
              <span>{value === null ? "Incomplete" : money(value)}</span>
            </div>
          ))}
        <h3>Source rows</h3>
        {r.rows.map((row, i) => (
          <div key={i} className="entry">
            <strong>
              {v.inputs.kind === "mix" && v.inputs.sales[i]?.day} · {row.item} ·{" "}
              {row.quantity} portions ·{" "}
              {row.recipe_id
                ? row.food
                  ? "Costed"
                  : "Missing cost"
                : "Unmapped"}
            </strong>
            <small>
              {row.estimated ? "Estimated" : "Observed"} revenue{" "}
              {money(row.revenue)} · Ingredients {money(row.food)} · Packaging{" "}
              {money(row.packaging)} · Contribution {money(row.contribution)}
            </small>
          </div>
        ))}
        <small>
          {r.recorded
            ? "Recorded COGS less theoretical ingredients " +
              money(r.difference, true) +
              " · Differences may reflect timing or scope."
            : "COGS comparison requires full coverage, matching net sales and a compatible statement."}
        </small>
      </>
    );
  return null;
}
