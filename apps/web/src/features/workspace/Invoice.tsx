import type { Schema } from "../../api/client";
import { Field, Pick, Check, Rows, units, type FormProps } from "./fields";
export function Invoice({
  p,
  set: updateInvoice,
}: FormProps<Schema["Invoice"]>) {
  // A changed bill must be offered to Cash again. Serving volume only
  // affects the comparison, so it can be adjusted independently.
  function set(next: Schema["Invoice"]) {
    updateInvoice({ ...next, obligation: false });
  }
  return (
    <>
      <div className="gridform">
        <Field
          label="Supplier"
          value={p.supplier}
          on={(supplier) => set({ ...p, supplier })}
        />
        <Field
          label="Invoice number"
          value={p.number}
          on={(number) => set({ ...p, number })}
        />
        <Field
          label="Invoice date"
          type="date"
          value={p.issued}
          on={(issued) => set({ ...p, issued })}
        />
        <Field
          label="Due date"
          type="date"
          value={p.due}
          on={(due) => set({ ...p, due: due || null })}
        />
        <Pick
          label="Payment status"
          value={p.status}
          options={{ unpaid: "Unpaid", paid: "Paid" }}
          on={(status) => set({ ...p, status })}
        />
      </div>
      <Rows<Schema["Purchase"]>
        items={p.items}
        add={{
          description: "",
          quantity: "1",
          size: "",
          unit: "kg",
          unit_price: "",
        }}
        title="Item"
        on={(items) => set({ ...p, items })}
      >
        {(x, update) => {
          const patch = (changes: Partial<Schema["Purchase"]>) =>
            update({ ...changes, approved: false });
          return (
            <>
              <div className="gridform">
                <Field
                  label="Description"
                  value={x.description}
                  on={(description) => patch({ description })}
                />
                <Field
                  label="Pack count"
                  value={x.quantity}
                  type="decimal"
                  on={(quantity) => patch({ quantity })}
                />
                <Field
                  label="Pack size"
                  value={x.size}
                  type="decimal"
                  on={(size) => patch({ size })}
                />
                <Pick
                  label="Unit"
                  value={x.unit}
                  options={units}
                  on={(unit) => patch({ unit })}
                />
                <Field
                  label="Price per pack"
                  value={x.unit_price}
                  type="money"
                  on={(unit_price) => patch({ unit_price })}
                />
                <Field
                  label="Exclude with reason"
                  value={x.excluded}
                  on={(v) => patch({ excluded: v || null })}
                />
              </div>
              {!x.excluded && (
                <>
                  <div className="gridform">
                    <Field
                      label="Ingredient (optional)"
                      list="ingredients"
                      value={x.ingredient}
                      on={(v) => patch({ ingredient: v || null })}
                    />
                    <Field
                      label="Usable yield (%)"
                      type="decimal"
                      value={x.usable_percent}
                      on={(v) => patch({ usable_percent: v || null })}
                    />
                  </div>
                  {x.ingredient && (
                    <Check
                      value={x.approved}
                      on={(approved) => update({ approved })}
                    >
                      Approve this ingredient price
                    </Check>
                  )}
                </>
              )}
            </>
          );
        }}
      </Rows>
      <div className="gridform">
        {(["tax", "freight", "fees", "credits", "total"] as const).map((k) => (
          <Field
            key={k}
            label={k[0].toUpperCase() + k.slice(1)}
            type="money"
            value={p[k]}
            on={(v) => set({ ...p, [k]: v })}
          />
        ))}
        <Field
          label="Servings to compare"
          type="decimal"
          value={p.portions}
          on={(portions) => updateInvoice({ ...p, portions })}
        />
      </div>
      <small>
        Add tax, freight and fees. Credits reduce the bill. Mapped prices use
        item totals only. No expenses are posted.
      </small>
      {p.status === "unpaid" && (
        <Check
          value={p.obligation}
          on={(obligation) => updateInvoice({ ...p, obligation })}
        >
          Offer this bill in Cash for explicit inclusion
        </Check>
      )}
    </>
  );
}
