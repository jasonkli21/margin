import { Insights } from "./workspace/Insights";
import { ExportFile } from "./Portability";
import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AreaChart,
  Area,
  ResponsiveContainer,
  CartesianGrid,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowDownRight,
  ArrowUpRight,
  ArrowRight,
  CalendarDays,
  Check,
  ChevronRight,
  Plus,
  Store,
  Scale,
  TrendingUp,
  Percent,
  Wallet,
  FileText,
} from "lucide-react";
import {
  periods,
  prefix,
  request,
  type Business,
  type Schema,
  type Report,
  type Period,
} from "../api/client";
import { categories, sources } from "../api/catalog.json";
import {
  Failure,
  Loading,
  month,
  money,
  percent,
  Select,
  shift,
  Modal,
} from "../ui";
import { PeriodList, Start } from "./Statements";

type SampleData = {
  reports: Report[];
  bridges: Record<string, Schema["Bridge"]>;
};
const labels: Record<string, string> = {
  ...categories,
  net_sales: "Net sales",
  gross: "Gross profit",
  loaded: "Loaded labor",
  prime: "Prime cost",
  costs: "Operating costs",
  profit: "Operating profit",
  net: "Net result",
  margin: "Operating margin",
};
const groups = [
  "net_sales",
  "cogs",
  "gross",
  "loaded",
  "labor",
  "employer",
  "owner",
  "prime",
  "occupancy",
  "utilities",
  "other",
  "depreciation",
  "costs",
  "profit",
  "income",
  "interest",
  "nonoperating",
  "tax",
  "net",
];

export function Sample({ start }: { start: () => void }) {
  const path = useLocation().pathname;
  const query = useQuery({
    queryKey: ["sample"],
    queryFn: async () =>
      (await (await fetch("/sample.json")).json()) as SampleData,
  });
  if (query.error) return <Failure error={query.error} retry={query.refetch} />;
  if (!query.data) return <Loading />;
  const items = query.data.reports
    .map((r) => ({
      month: r.month,
      current: r.id,
      draft: null,
      draft_version: null,
      history: [r.id],
      basis: r.inputs.basis,
      zone: r.zone,
      engine: r.engine,
      profit: r.totals.amounts.profit,
    }))
    .reverse();
  if (path === "/statements")
    return (
      <>
        <div className="heading">
          <h1>Statements</h1>
          <button onClick={start}>
            Create my workspace <ArrowRight size={15} />
          </button>
        </div>
        <PeriodList items={items} />
      </>
    );
  return (
    <>
      <Dashboard items={items} sample={query.data} />
      <details className="card panel">
        <summary>Worked example · Reviewing a decision</summary>
        <p>
          A fictional café earned $2,000 in January and planned $2,700 for
          February. Reported profit was $2,260. That’s $260 up from January but
          $440 below plan. Sales fell $200 short and costs exceeded plan by
          $240. A monthly total cannot tell us what a single shift earned.
        </p>
      </details>
    </>
  );
}
export function Overview({ b }: { b: Business }) {
  const q = useQuery({
    queryKey: [b.id, "periods"],
    queryFn: () => periods(b),
  });
  if (q.error) return <Failure error={q.error} retry={q.refetch} />;
  if (!q.data) return <Loading />;
  if (!q.data.some((p) => p.current))
    return (
      <>
        <Start b={b} items={q.data} />
        <Insights b={b} />
      </>
    );
  return (
    <>
      <Dashboard items={q.data} b={b} />
      <Insights b={b} />
    </>
  );
}
function Dashboard({
  items,
  b,
  sample,
}: {
  items: Period[];
  b?: Business;
  sample?: SampleData;
}) {
  const [params, setParams] = useSearchParams();
  const published = items.filter((p) => p.current);
  const revision =
    published
      .flatMap((p) => p.history)
      .find((id) => id === params.get("revision")) ?? published[0].current!;
  const period =
    published.find((p) => p.history.includes(revision)) || published[0];
  const others = published.filter((p) => p !== period);
  const compare =
    (params.get("compare") === ""
      ? ""
      : others.find((p) => p.current === params.get("compare"))?.current) ??
    (others.find((p) => p.month === shift(period.month, -1))?.current ||
      others.find((p) => p.month < period.month)?.current ||
      "");
  const q = useQuery({
    queryKey: [b?.id, "overview", revision, compare],
    enabled: !!b,
    queryFn: ({ signal }) =>
      request<Schema["Overview"]>(
        prefix(b!) +
          "/overview?revision=" +
          revision +
          (compare ? "&compare=" + compare : ""),
        { signal },
      ),
  });
  const r = sample
    ? (sample.reports.find((x) => x.id === revision) ?? sample.reports.at(-1))
    : q.data?.report;
  const old = sample
    ? sample.reports.find((x) => x.id === compare)
    : q.data?.prior;
  const bridge = sample
    ? sample.bridges[r?.id + "/" + old?.id]
    : q.data?.bridge;
  const [detail, show] = useState<{ report: Report; key: string }>();
  const [correct, setCorrect] = useState(false);
  if (q.error) return <Failure error={q.error} retry={q.refetch} />;
  if (
    (params.has("revision") && params.get("revision") !== revision) ||
    (params.has("compare") && params.get("compare") !== compare)
  ) {
    return (
      <div role="alert">
        This report or comparison is unavailable.{" "}
        <button onClick={() => setParams({})}>Open latest report</button>
      </div>
    );
  }
  if (!r) return <Loading />;
  const open = (key: string, report = r) => show({ key, report });
  const superseded = period.current !== r.id;
  const status = superseded ? "Superseded" : "Published";
  const figures = r.totals.amounts;
  return (
    <>
      <div className="heading">
        <div>
          <h1>Overview</h1>
          <div className="meta">
            <Store size={15} />
            {b?.name || "Juniper Kitchen"} <i />{" "}
            <span className="capitalize">{r.inputs.basis} basis</span>
            <i />
            <span className="status">
              <Check size={14} />
              {status}
              {r.sequence > 1 ? " · v" + r.sequence : ""}
            </span>
          </div>
        </div>
        <div className="actions filters">
          {b && !superseded && (
            <Link className="button" to={"/decisions?base=" + r.id}>
              Model a decision <ArrowRight size={15} />
            </Link>
          )}
          <Select
            label="Report month"
            value={r.id}
            options={Object.fromEntries(
              published.flatMap((p) =>
                p.history.map((id, i) => [
                  id,
                  month(p.month) + (i ? " · v" + (p.history.length - i) : ""),
                ]),
              ),
            )}
            onChange={(id) => setParams({ revision: id })}
            icon={<CalendarDays size={16} />}
          />
          {others.length > 0 && (
            <Select
              label="Compare with"
              icon={<Scale size={16} />}
              value={compare}
              options={{
                "": "No comparison",
                ...Object.fromEntries(
                  others.map((p) => [p.current!, "vs. " + month(p.month)]),
                ),
              }}
              onChange={(id) => setParams({ revision: r.id, compare: id })}
            />
          )}
        </div>
      </div>
      {b && (
        <div className="spread">
          <ExportFile b={b} scope="statement" revision={r.id} />
          {!superseded && <Related b={b} target={r.month} />}
        </div>
      )}
      {q.data?.reason && <div className="note">{q.data.reason}</div>}
      {old &&
        bridge &&
        (!bridge.growth || !bridge.sales_growth || !bridge.points) && (
          <div className="note">
            Growth requires a positive prior amount. Margin changes require
            positive sales in both months.
          </div>
        )}
      {r.warnings.map((w) => (
        <p key={w} className="note">
          {w}
        </p>
      ))}
      <div className="metrics">
        {(
          [
            ["net_sales", Wallet, bridge?.sales_delta, bridge?.sales_growth],
            ["profit", TrendingUp, bridge?.delta, bridge?.growth],
            ["margin", Percent, bridge?.points, null],
          ] as const
        ).map(([k, Icon, delta, rate]) => (
          <button
            key={k}
            className="card metric"
            onClick={() => open(k === "margin" ? "profit" : k)}
          >
            <span className="metric-label">
              <Icon size={17} />
              {labels[k]}
              <ArrowUpRight size={16} className="ml-auto" />
            </span>
            <strong className={money(figures[k]).length > 12 ? "large" : ""}>
              {k === "margin" ? percent(r.totals.margin) : money(figures[k])}
            </strong>
            {delta != null && old ? (
              <span className="difference">
                <span
                  className={delta.startsWith("-") ? "down pill" : "up pill"}
                >
                  {delta.startsWith("-") ? (
                    <ArrowDownRight size={15} />
                  ) : (
                    <ArrowUpRight size={15} />
                  )}
                  {k === "margin"
                    ? percent(delta, true, true)
                    : rate != null
                      ? percent(rate, false, true)
                      : money(delta, true)}
                </span>
                {k !== "margin" && rate != null && money(delta, true)} vs.{" "}
                {month(old.month)}
              </span>
            ) : (
              <small>
                {k === "margin"
                  ? r.totals.unavailable || "Profit as a share of sales"
                  : month(r.month)}
              </small>
            )}
          </button>
        ))}
      </div>
      <div className="panels">
        {published.length >= 3 &&
          !superseded &&
          r.inputs.basis !== "unknown" && (
            <Trend
              items={published}
              revision={r}
              choose={(id) => setParams({ revision: id })}
            />
          )}
        {bridge && old ? (
          <Drivers bridge={bridge} old={old} current={r} open={open} />
        ) : (
          <div className="card panel">
            <h2>Compare operating profit</h2>
            <p>
              {others.length
                ? "Choose another published month with the same reporting basis."
                : "Add a second month to see which accounts changed profit."}
            </p>
            <Link className="button" to="/statements">
              <Plus size={16} /> Add statement
            </Link>
          </div>
        )}
      </div>
      <section className="card statement">
        <div className="spread">
          <div>
            <h2>Income statement</h2>
            <small>
              {month(r.month)} · USD ·{" "}
              {r.imported ? "Reconciled CSV" : "Self-reported"} · v{r.sequence}
            </small>
          </div>
          {b &&
            !superseded &&
            (period.draft ? (
              <Link className="button" to={"/statements/" + period.draft}>
                Resume correction
              </Link>
            ) : (
              <button onClick={() => setCorrect(true)}>
                Correct statement
              </button>
            ))}
        </div>
        <div className="table-wrap">
          <table aria-label="Income statement in USD">
            <thead>
              <tr>
                <th>Category</th>
                <th>
                  {month(r.month, true)} {r.month.slice(0, 4)}
                </th>
                <th>% of sales</th>
                {old && bridge && (
                  <>
                    <th>
                      {month(old.month, true)} {old.month.slice(0, 4)}
                    </th>
                    <th>Change</th>
                    <th>Share change</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {groups.map((k) => (
                <tr
                  key={k}
                  className={
                    ["net_sales", "gross", "profit", "net"].includes(k)
                      ? "total"
                      : ""
                  }
                >
                  <th>
                    <button className="plain" onClick={() => open(k)}>
                      <ChevronRight size={15} />
                      {["owner", "labor", "employer"].includes(k) ? (
                        <span className="subgroup">{labels[k]}</span>
                      ) : (
                        labels[k]
                      )}
                    </button>
                  </th>
                  <td>
                    <button className="plain" onClick={() => open(k)}>
                      {money(figures[k])}
                    </button>
                  </td>
                  <td>{percent(r.totals.shares[k])}</td>
                  {bridge && old && (
                    <>
                      <td>
                        <button className="plain" onClick={() => open(k, old)}>
                          {money(old.totals.amounts[k])}
                        </button>
                      </td>
                      <td>{money(bridge.changes[k], true)}</td>
                      <td>{percent(bridge.share_changes[k], true, true)}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details>
          <summary>Source, coverage & exclusions</summary>
          <Source report={r} />
        </details>
      </section>
      {detail && (
        <Modal title={labels[detail.key]} close={() => show(undefined)}>
          <p>
            {month(detail.report.month)} · {detail.report.inputs.basis} · v
            {detail.report.sequence}
          </p>
          <Source report={detail.report} group={detail.key} />
        </Modal>
      )}
      {b && correct && (
        <Start
          b={b}
          items={items}
          correction={period}
          close={() => setCorrect(false)}
        />
      )}
    </>
  );
}

function Source({ report: r, group }: { report: Report; group?: string }) {
  const keys = group ? sources[group as keyof typeof sources] : null;
  return (
    <div className="stack">
      {!group && (
        <>
          <small>
            {r.zone} ·{" "}
            {r.imported ? r.inputs.convention : "Positive expense convention"} ·
            Engine {r.engine}
          </small>
          {r.totals.amounts.labor_in_cogs &&
            r.totals.amounts.labor_in_cogs !== "0" && (
              <div>
                Moved {money(r.totals.amounts.labor_in_cogs)} from cost of goods
                sold to loaded labor. Operating profit is unchanged.
              </div>
            )}
          {Object.entries(r.inputs.coverage || {}).map(([k, v]) => (
            <div key={k}>
              {labels[k]} ·{" "}
              {v === "zero" ? "Confirmed zero" : "Included elsewhere"}
            </div>
          ))}
          {r.imported && (
            <p>
              Source net sales {money(r.source.amounts.net_sales)} · bottom line{" "}
              {money(r.source.amounts.net)} · both matched before adjustments
            </p>
          )}
        </>
      )}
      {r.inputs.lines.map(
        (x, i) =>
          (!keys || (x.included && keys.some((k) => k === x.category))) && (
            <div className="spread source" key={i}>
              <div>
                {x.label}
                <small>
                  {x.key}{" "}
                  {x.source_key &&
                    x.source_key !== x.key &&
                    "(source " + x.source_key + ")"}{" "}
                  {x.category && labels[x.category]} · {x.origin} {x.row}{" "}
                  {x.reclassified && " · Labor moved out of COGS"} {x.reason}
                </small>
              </div>
              <div className="text-right">
                {x.included ? money(r.normalized[i]) : "Excluded"}
                <small>Source {money(x.source)}</small>
              </div>
            </div>
          ),
      )}
      {keys &&
        !r.inputs.lines.some(
          (x) => x.included && keys.some((k) => k === x.category),
        ) && (
          <p>
            {r.inputs.coverage?.[group || ""] === "elsewhere" &&
              "Included elsewhere. "}
            No separate booked amount. Other omissions were acknowledged at
            publication.
          </p>
        )}
    </div>
  );
}
function Drivers({
  bridge,
  old,
  current,
  open,
}: {
  bridge: Schema["Bridge"];
  old: Report;
  current: Report;
  open: (k: string, r: Report) => void;
}) {
  const [all, set] = useState(false);
  const rows = bridge.effects.filter((e) => e.impact !== "0");
  return (
    <section className="card panel drivers">
      <div className="spread">
        <h2>What changed</h2>
        <button className="plain link" onClick={() => set(!all)}>
          {all ? "Show less" : "View bridge"} <ArrowRight size={15} />
        </button>
      </div>
      <small>Operating profit vs. {month(old.month)}</small>
      {(all ? bridge.effects : rows.slice(0, 4)).map((e) => (
        <div key={e.category}>
          <button
            className="driver"
            onClick={() =>
              open(e.category, e.presence === "Removed" ? old : current)
            }
          >
            <span
              className={
                e.impact === "0" ? "" : e.impact.startsWith("-") ? "down" : "up"
              }
            >
              {e.impact === "0" ? (
                "—"
              ) : e.impact.startsWith("-") ? (
                <ArrowDownRight />
              ) : (
                <ArrowUpRight />
              )}
            </span>
            <span>
              {labels[e.category]} {e.presence && " · " + e.presence}{" "}
              {e.reclassified && " · Reclassified"}
            </span>
            <b>{money(e.impact, true)}</b>
          </button>
          {all && (
            <small className="driver-info">
              <button className="plain" onClick={() => open(e.category, old)}>
                {month(old.month, true)} {money(old.totals.amounts[e.category])}
              </button>{" "}
              →{" "}
              <button
                className="plain"
                onClick={() => open(e.category, current)}
              >
                {month(current.month, true)}{" "}
                {money(current.totals.amounts[e.category])}
              </button>{" "}
              ·{" "}
              {e.growth === null
                ? "Growth unavailable · prior amount not positive"
                : percent(e.growth, false, true)}{" "}
              · {percent(e.points, true, true)}
            </small>
          )}
        </div>
      ))}
      {!rows.length && <p>No change in operating categories.</p>}
      <div className="spread driver-total">
        <b>
          {!all && rows.length > 4
            ? "Total including " + (rows.length - 4) + " more"
            : "Total profit change"}
        </b>
        <b>{money(bridge.delta, true)}</b>
      </div>
    </section>
  );
}

function Trend({
  items,
  revision,
  choose,
}: {
  items: Period[];
  revision: Report;
  choose: (id: string) => void;
}) {
  const [range, setRange] = useState("6");
  const last = revision.month;
  const data = Array.from({ length: Number(range) }, (_, i) => {
    const key = shift(last, i - Number(range) + 1);
    const p = items.find((x) => x.month === key);
    return {
      key,
      name: month(key, true),
      amount:
        p?.basis === revision.inputs.basis &&
        p.zone === revision.zone &&
        p.engine === revision.engine
          ? p.profit
          : null,
      id: p?.current,
    };
  });
  return (
    <section className="card panel trend">
      <div className="spread">
        <h2>Operating profit</h2>
        <Select
          label="Trend range"
          value={range}
          onChange={setRange}
          options={{ 6: "Last 6 months", 12: "Last 12 months" }}
        />
      </div>
      <div className="chart" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 18, right: 18, bottom: 0, left: 0 }}
          >
            <defs>
              <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#327561" stopOpacity=".22" />
                <stop offset="100%" stopColor="#327561" stopOpacity=".01" />
              </linearGradient>
            </defs>
            <CartesianGrid
              vertical={false}
              strokeDasharray="3 4"
              stroke="#dedfdc"
            />
            <XAxis
              axisLine={false}
              tickLine={false}
              dataKey="name"
              dy={9}
              tick={{ fill: "#646966", fontSize: 12 }}
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              width={57}
              tick={{ fill: "#646966", fontSize: 12 }}
              tickFormatter={(x) =>
                Intl.NumberFormat("en-US", {
                  notation: "compact",
                  style: "currency",
                  currency: "USD",
                  maximumFractionDigits: 1,
                }).format(x / 100)
              }
              domain={["auto", "auto"]}
            />
            <Tooltip
              formatter={(_, __, entry) => [
                money(entry.payload.amount),
                "Profit",
              ]}
            />
            <Area
              type="monotone"
              dataKey={(d) => (d.amount === null ? null : Number(d.amount))}
              stroke="#226550"
              strokeWidth={2.6}
              dot={{ r: 4, fill: "#fff", strokeWidth: 2 }}
              fill="url(#fill)"
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <details>
        <summary>View monthly values</summary>
        <small>
          Current published versions only. Gaps indicate missing months or a
          different basis, time zone or calculation version.
        </small>
        {data.map((d) => (
          <button
            key={d.key}
            disabled={!d.id}
            className="driver"
            onClick={() => d.id && choose(d.id)}
          >
            <FileText size={15} />
            {month(d.key)} <b>{money(d.amount)}</b>
          </button>
        ))}
      </details>
    </section>
  );
}

function Related({ b, target }: { b: Business; target: string }) {
  const q = useQuery({
    queryKey: [b.id, "related", target],
    queryFn: () =>
      request<Schema["Listing"][]>(prefix(b) + "/plans?target=" + target),
  });
  if (!q.data?.length) return null;
  return (
    <div className="actions">
      {q.data.slice(0, 3).map((v) => (
        <Link
          key={v.id}
          className="link"
          to={"/decisions?plan=" + v.plan_id + "&version=" + v.id}
        >
          Review {v.name} · v{v.sequence}
        </Link>
      ))}
      {q.data.length > 3 && <Link to="/decisions">All decisions</Link>}
    </div>
  );
}
