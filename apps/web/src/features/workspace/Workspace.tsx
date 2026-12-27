import { Link, useLocation, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { prefix, request, type Business } from "../../api/client";
import { Failure, Loading } from "../../ui";
import { Catalog } from "./Catalog";
import { Editor } from "./WorkEditor";
import {
  url,
  names,
  read,
  convert,
  type Library,
  type Kind,
  type Work,
} from "./fields";
import "./workspace.css";
const forecast: Kind[] = ["forecast", "budget", "tracking", "cash"];
const menu: Kind[] = ["ingredient", "recipe", "mix", "invoice"];
const intro = {
  forecast:
    "Project operating results for the next 12 months. Start with up to three consecutive statements or your own amounts.",
  budget:
    "Publish a spending plan. Start here with monthly targets or open a saved forecast to copy it.",
  tracking:
    "Track profit against saved plans and inspect which lines account for each change.",
  cash: "Check daily balances over 13 weeks. Only dated cash movements count.",
  ingredient:
    "Record purchase prices and usable yields to see how supplier changes affect each dish.",
  recipe:
    "Estimate food cost and contribution per serving at the prices available on a chosen date.",
  mix: "Match daily item sales to effective recipes. Compare theoretical ingredients with compatible recorded costs.",
  invoice:
    "Review a supplier bill before updating prices or offering an unpaid balance in Cash.",
};
function blank(k: Kind, b: Business, lib: Library): Work {
  const day = lib.today,
    month = day.slice(0, 7);
  const last = lib.published.find((r) => r.zone === b.zone);
  switch (k) {
    case "forecast":
    case "budget":
      return {
        kind: k,
        name: k === "forecast" ? "Rolling forecast" : "Annual budget",
        as_of: last?.month ?? month,
        basis:
          last?.basis === "accrual" || (!last && b.basis === "accrual")
            ? "accrual"
            : "cash",
        method:
          last && last.basis !== "unknown" && k === "forecast"
            ? "mean"
            : "manual",
        monthly_growth: "0",
      };
    case "tracking":
      return { kind: k, name: "Performance", plans: [] };
    case "cash":
      return {
        kind: k,
        name: "Base case",
        start: day,
        opening: "",
        reserve: "",
        opening_status: "estimated",
        events: [],
      };
    case "ingredient":
      return {
        kind: k,
        supplier: "",
        ingredient: "",
        product: "",
        effective: day,
        packs: "1",
        size: "",
        unit: "kg",
        cost: "",
        usable_percent: "",
        portions: "1",
      };
    case "recipe":
      return {
        kind: k,
        name: "",
        effective: day,
        price: "",
        portions: "1",
        packaging: "0",
        ingredients: [{ ingredient: "", unit: "g", amount: "" }],
      };
    case "mix":
      return { kind: k, month, name: "POS " + month, sales: [] };
    case "invoice":
      return {
        kind: k,
        supplier: "",
        number: "",
        issued: day,
        status: "unpaid",
        items: [],
        tax: "",
        freight: "",
        fees: "",
        credits: "",
        total: "",
        portions: "1",
      };
  }
}
export default function Workspace({ b }: { b: Business }) {
  const [params] = useSearchParams();
  const { pathname, search } = useLocation();
  const tabs = pathname === "/menu" ? menu : forecast;
  const kind = tabs.find((k) => k === params.get("tab")) ?? tabs[0];
  const id = params.get("id");
  const library = useQuery({
    queryKey: [b.id, "workspace"],
    queryFn: () => request<Library>(prefix(b) + "/workspace"),
  });
  const saved = useQuery({
    queryKey: [b.id, "workspace", id],
    queryFn: () => read(b, id!),
    enabled: !!id,
  });
  const from = params.get("from");
  const seed = useQuery({
    queryKey: [b.id, "workspace", from],
    queryFn: () => read(b, from!),
    enabled: !!from,
  });
  const failed = [library, saved, seed].find(
    (query) => query.error && !query.data,
  );
  if (failed)
    return <Failure error={failed.error} retry={() => void failed.refetch()} />;
  if (!library.data || (id && !saved.data) || (from && !seed.data))
    return <Loading />;
  const lib = library.data;
  const records = lib.versions.filter((x) => x.kind === kind);
  const v = saved.data;
  let start = blank(kind, b, lib);
  if (v && v.inputs.kind !== kind)
    return <Failure error={Error("Version unavailable in this section.")} />;
  if (seed.data && kind === "budget" && seed.data.inputs.kind === "forecast")
    start = {
      kind: "budget",
      name: "Annual budget",
      source: seed.data.id,
      method: "copy",
      as_of: seed.data.inputs.as_of,
      basis: seed.data.inputs.basis,
    };
  if (seed.data && kind === "tracking")
    start = { kind: "tracking", plans: [seed.data.id], name: "Performance" };
  if (seed.data && kind === "cash" && seed.data.inputs.kind === "cash")
    start = {
      ...convert(seed.data.inputs),
      alternative_to: from,
      name: "Alternative",
    };
  return (
    <div className="workspace">
      <div className="heading">
        <div>
          <h1>{tabs === menu ? "Menu" : "Forecast"}</h1>
          <div className="meta">
            {b.name} · USD · {b.zone}
          </div>
        </div>
        <div className="switcher" role="navigation" aria-label="Workspace">
          {tabs.map((k) => (
            <Link
              key={k}
              aria-current={k === kind ? "page" : undefined}
              to={url(k)}
            >
              {names[k]}
            </Link>
          ))}
        </div>
      </div>
      <div className={"workgrid" + (v ? " saved" : "")}>
        <aside className="stack">
          <div>
            <h2>{names[kind]}</h2>
            <p>{intro[kind]}</p>
            {(v || seed.data) && (
              <Link className="button" to={url(kind)}>
                {kind === "cash"
                  ? "New cash schedule"
                  : kind === "mix"
                    ? "New sales mix"
                    : "New " + (kind === "tracking" ? "comparison" : kind)}
              </Link>
            )}
          </div>
          {records.length > 0 && (
            <details open={window.innerWidth > 820}>
              <summary>Saved versions · {records.length}</summary>
              <div className="versions">
                {records.map((x) => (
                  <Link
                    key={x.id}
                    aria-current={x.id === id ? "page" : undefined}
                    to={url(kind, x.id)}
                  >
                    {x.title} · v{x.sequence}
                    <small>
                      {new Date(x.created_at).toLocaleDateString("en-US", {
                        timeZone: b.zone,
                      })}{" "}
                      · {x.current ? "Latest" : "Earlier"}
                    </small>
                  </Link>
                ))}
              </div>
            </details>
          )}
        </aside>
        <section className="stack">
          {library.error && (
            <Failure error={library.error} retry={library.refetch} />
          )}
          {seed.data && (
            <div className="note">
              Starting from {seed.data.title} · v{seed.data.sequence}
            </div>
          )}
          {!v &&
            (kind === "ingredient" || kind === "recipe") &&
            lib.versions.some(
              (x) =>
                x.kind === kind ||
                (kind === "ingredient" && x.kind === "invoice"),
            ) && <Catalog b={b} lib={lib} recipes={kind === "recipe"} />}
          <Editor key={pathname + search} {...{ b, lib, kind, v, start }} />
        </section>
      </div>
    </div>
  );
}
