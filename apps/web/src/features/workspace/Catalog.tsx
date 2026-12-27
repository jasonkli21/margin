import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { type Business, type Schema, request, prefix } from "../../api/client";
import { money, percent, Failure } from "../../ui";
import { Field, type Library } from "./fields";

export function Catalog({
  b,
  lib,
  recipes,
}: {
  b: Business;
  lib: Library;
  recipes: boolean;
}) {
  const [date, set] = useState(lib.today);
  const q = useQuery({
    queryKey: [b.id, "menu", date],
    queryFn: () =>
      request<Schema["MenuView"]>(prefix(b) + "/menu?as_of=" + date),
    enabled: !!date,
  });
  const r = q.data;
  return (
    <div className="card panel stack">
      <div className="spread">
        <h2>{recipes ? "Current contribution" : "Price book"}</h2>
        <Field label="Prices as of" type="date" value={date} on={set} />
      </div>
      <Failure error={q.error} />
      {r &&
        (recipes ? (
          <>
            <small>
              Theoretical costs at selected prices. Open a dish for its original
              saved calculation. Contribution excludes overhead.
            </small>
            {r.unresolved.map((name) => (
              <div className="note" key={name}>
                {name} · review the ingredient conversion
              </div>
            ))}
            <div className="scroll">
              <table aria-label="Menu contribution per serving">
                <thead>
                  <tr>
                    <th>Dish</th>
                    <th>Contribution</th>
                    <th>Price</th>
                    <th>Ingredients</th>
                    <th>Food %</th>
                    <th>Packaging</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(r.dishes).map(([id, d]) => (
                    <tr key={id}>
                      <th>
                        <Link
                          className="sourceLink"
                          to={"/menu?tab=recipe&id=" + id}
                        >
                          {d.name}
                        </Link>
                      </th>
                      <td>{money(d.contribution)}</td>
                      <td>{money(d.price)}</td>
                      <td>
                        {d.food === null ? "Missing price" : money(d.food)}
                      </td>
                      <td>{percent(d.food_percent)}</td>
                      <td>{money(d.packaging)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="scroll">
            <table aria-label="Current ingredient prices">
              <thead>
                <tr>
                  <th>Ingredient</th>
                  <th>Supplier</th>
                  <th>Effective</th>
                  <th>Cost</th>
                  <th>Yield</th>
                  <th>Usable unit</th>
                </tr>
              </thead>
              <tbody>
                {r.prices.map(({ source, pack: x, per_unit_cents: rate }) => (
                  <tr key={x.ingredient}>
                    <th>
                      <Link
                        className="sourceLink"
                        to={
                          "/menu?tab=" +
                          lib.versions.find((v) => v.id === source)?.kind +
                          "&id=" +
                          source
                        }
                      >
                        {x.ingredient}
                      </Link>
                    </th>
                    <td>{x.supplier}</td>
                    <td>{x.effective}</td>
                    <td>{money(x.cost)}</td>
                    <td>{x.usable_percent}%</td>
                    <td>
                      {rate}¢ / {x.unit}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
    </div>
  );
}
