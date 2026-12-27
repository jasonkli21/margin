import { Review } from "./Review";
import { ExportFile } from "../Portability";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Users,
  Clock,
  TrendingUp,
  Building,
  Target,
  ArrowUpRight,
} from "lucide-react";
import {
  type Business,
  type Schema,
  periods,
  prefix,
  request,
} from "../../api/client";
import { Failure, Loading, money, month, Select } from "../../ui";
import { Comparison, Result, SourceLabel, assumptions } from "./Results";
import { Modeler, questions, type Question } from "./Modeler";
import type { Version } from "./form";
import "./decisions.css";

type Summary = Schema["Listing"];
function record(v: Summary | Version) {
  return "/decisions?plan=" + v.plan_id + "&version=" + v.id;
}
function status(v: Summary) {
  return v.baseline_id === v.current_revision
    ? "Published"
    : "Superseded baseline";
}

function useVersions(b: Business, plan?: string) {
  return useQuery({
    queryKey: [b.id, "decisions", plan],
    queryFn: async ({ signal }) => {
      const result: Summary[] = [];
      for (;;) {
        const page = await request<Summary[]>(
          prefix(b) +
            "/plans" +
            (plan ? "/" + plan + "/versions" : "") +
            "?offset=" +
            result.length,
          { signal },
        );
        result.push(...page);
        if (page.length < 50) return result;
      }
    },
  });
}
function Archive({
  b,
  v,
  toggle,
  selected,
}: {
  b: Business;
  v: Summary;
  toggle: (v: Summary) => void;
  selected: Summary[];
}) {
  const history = useVersions(b, v.plan_id);
  if (history.error)
    return <Failure error={history.error} retry={history.refetch} />;
  return (
    <>
      {history.data
        ?.filter((item) => item.sequence < v.sequence)
        .map((item) => (
          <Row key={item.id} v={item} selected={selected} toggle={toggle} />
        ))}
    </>
  );
}
function Row({
  v,
  toggle,
  selected,
  b,
}: {
  b?: Business;
  v: Summary;
  toggle: (v: Summary) => void;
  selected: Summary[];
}) {
  const [open, show] = useState(false);
  const checked = selected.some((x) => x.id === v.id);
  return (
    <div className="bill">
      <div className="spread">
        <div className="actions">
          <input
            aria-label={"Compare " + v.name + " v" + v.sequence}
            type="checkbox"
            disabled={!checked && selected.length === 3}
            checked={checked}
            onChange={() => toggle(v)}
          />
          <div>
            <Link className="link" to={record(v)}>
              {v.name} · v{v.sequence} <ArrowUpRight size={14} />
            </Link>
            <small>
              {v.mode === "full" ? "Full month" : "Extra staff or shift"} · for{" "}
              {month(v.target_month)}
            </small>
            <small>
              {v.outcome_status} · {status(v)} · {month(v.month)} v
              {v.revision_number} · {v.basis} ·{" "}
              {v.imported ? "Reconciled CSV" : "Self-reported"}
            </small>
          </div>
        </div>
        <div>
          <small>Profit change</small>
          <b>{money(v.delta, true)}</b>
        </div>
      </div>
      {b && v.sequence > 1 && (
        <>
          <button
            className="link"
            aria-expanded={open}
            onClick={() => show(!open)}
          >
            {open ? "Hide" : "Show"} older versions
          </button>
          {open && <Archive b={b} v={v} selected={selected} toggle={toggle} />}
        </>
      )}
    </div>
  );
}
function Library({ b }: { b: Business }) {
  const saved = useVersions(b);
  const [selected, choose] = useState<Summary[]>([]);
  const compatible = selected.every(
    (v) =>
      v.baseline_id === selected[0].baseline_id &&
      v.mode === selected[0].mode &&
      v.target_month === selected[0].target_month,
  );
  if (saved.error) return <Failure error={saved.error} retry={saved.refetch} />;
  if (!saved.data) return <Loading />;
  return (
    <section className="card panel stack">
      <div className="spread">
        <h2>Saved decisions</h2>
        {selected.length > 0 && compatible && (
          <Link
            className="button"
            to={"/decisions?compare=" + selected.map((v) => v.id).join(",")}
          >
            Compare selected ({selected.length})
          </Link>
        )}
      </div>
      <small>
        {saved.data.length
          ? "Select up to three versions based on the same statement, target month and decision type."
          : "Save a decision to keep its assumptions and compare alternatives here."}
      </small>
      {selected.length > 0 && (
        <div className="actions">
          {selected.map((v) => (
            <button
              key={v.id}
              onClick={() =>
                choose(selected.filter((item) => item.id !== v.id))
              }
            >
              Remove {v.name} · v{v.sequence}
            </button>
          ))}
        </div>
      )}
      {!compatible && (
        <div className="note">
          These versions have different baselines, target months or decision
          types. Choose matching versions.
        </div>
      )}
      <div>
        {saved.data.map((v) => (
          <Row
            key={v.id}
            b={b}
            v={v}
            selected={selected}
            toggle={(x) =>
              choose(
                selected.some((y) => y.id === x.id)
                  ? selected.filter((y) => y.id !== x.id)
                  : [...selected, x],
              )
            }
          />
        ))}
      </div>
    </section>
  );
}

function Home({ b, revision }: { b: Business; revision: string | null }) {
  const query = useQuery({
    queryKey: [b.id, "periods"],
    queryFn: () => periods(b),
  });
  const [, go] = useSearchParams();
  if (query.error) return <Failure error={query.error} retry={query.refetch} />;
  if (!query.data) return <Loading />;
  const published = query.data.filter((x) => x.current);
  if (!published.length)
    return (
      <div className="card panel stack">
        <h1>Decisions</h1>
        <div>Publish a statement to start planning.</div>
        <Link className="button" to="/statements">
          Create a statement
        </Link>
      </div>
    );
  const p = revision
    ? published.find((x) => x.current === revision)
    : published[0];
  if (!p) return <Unavailable />;
  const icons = {
    staff: Users,
    shift: Clock,
    price: TrendingUp,
    rent: Building,
    goal: Target,
  };
  return (
    <div className="stack">
      <div className="spread">
        <div>
          <h1>Decisions</h1>
          <div className="meta">
            Published · v{p.history.length} · {p.basis} basis ·{" "}
            {money(p.profit)} operating profit
          </div>
        </div>
        <Select
          label="Published baseline"
          value={p.current!}
          options={Object.fromEntries(
            published.map((x) => [x.current, month(x.month)]),
          )}
          onChange={(base) => go({ base })}
        />
      </div>
      <h2>What are you considering?</h2>
      <div className="questions">
        {(Object.keys(questions) as Question[]).map((k) => {
          const Icon = icons[k];
          return (
            <Link
              key={k}
              className="card"
              to={"/decisions?base=" + p.current + "&question=" + k}
            >
              <Icon size={21} />
              <b>{questions[k]}</b>
              <small>
                {k === "staff" || k === "shift"
                  ? "Extra sales needed"
                  : "Full month & targets"}
              </small>
            </Link>
          );
        })}
      </div>
      <Library b={b} />
    </div>
  );
}
function Unavailable() {
  return (
    <div className="note">
      This selection is unavailable.{" "}
      <Link to="/decisions" className="link">
        Choose a published month
      </Link>
    </div>
  );
}

function Saved({ b, v }: { b: Business; v: Version }) {
  const history = useVersions(b, v.plan_id);
  const stale = v.baseline_id !== v.current_revision;
  return (
    <div className="stack">
      <div className="spread">
        <div>
          <h1>
            {v.name} · v{v.sequence}
          </h1>
          <h3>For {month(v.target_month)}</h3>
        </div>
        {v.latest === v.sequence && (
          <Link className="button" to={record(v) + "&edit=1"}>
            {v.retired
              ? "Review model upgrade"
              : stale
                ? "Review correction"
                : "Edit or save alternative"}
          </Link>
        )}
      </div>
      {stale && (
        <div className="note">
          Superseded baseline · These saved results still use the original
          statement. Review the correction on the latest version to update this
          plan.
        </div>
      )}
      {v.retired && (
        <div className="note">
          Retired model. Review an upgrade before recalculating.
        </div>
      )}
      <Review key={v.id} b={b} v={v} />
      <div className="decision-layout">
        <div className="stack">
          <section className="card panel stack">
            <h2>{v.mode === "full" ? "Full month" : "Extra staff or shift"}</h2>
            <SourceLabel base={v.preview.baseline} />
            <Link to={"/?revision=" + v.baseline_id} className="link">
              View original statement
            </Link>
            {assumptions(v.preview).map(([key, value]) => (
              <div className="spread" key={key}>
                {key}
                <b>{value}</b>
              </div>
            ))}
            <small>
              {v.engine} · Saved {new Date(v.created_at).toLocaleString()}
            </small>
          </section>
          <section className="card panel stack">
            <h2>Version history</h2>
            <Failure error={history.error} retry={history.refetch} />
            {history.data?.map((x) => (
              <Link
                key={x.id}
                className="link"
                aria-current={x.id === v.id ? "page" : undefined}
                to={record(x)}
              >
                v{x.sequence} · {x.name} · {month(x.target_month)} · {status(x)}{" "}
                v{x.revision_number}
              </Link>
            ))}
          </section>
        </div>
        <Result preview={v.preview} />
      </div>
    </div>
  );
}
function Editor({
  b,
  revision,
  question,
  old,
}: {
  b: Business;
  revision: string;
  question: Question;
  old?: Version;
}) {
  const query = useQuery({
    queryKey: [b.id, "baseline", revision],
    refetchOnReconnect: false,
    queryFn: ({ signal }) =>
      request<Schema["Source"]>(
        prefix(b) + "/baselines/" + encodeURIComponent(revision),
        { signal },
      ),
  });
  if (query.error) return <Failure error={query.error} retry={query.refetch} />;
  if (!query.data || query.isFetching) return <Loading />;
  if (query.data.current_revision !== revision) return <Unavailable />;
  return (
    <Modeler b={b} base={query.data.baseline} question={question} old={old} />
  );
}
function Detail({
  b,
  plan,
  version,
  edit,
}: {
  b: Business;
  plan: string;
  version: string | null;
  edit: boolean;
}) {
  const data = useQuery({
    queryKey: [b.id, "decision", plan, version],
    refetchOnReconnect: !edit,
    queryFn: ({ signal }) =>
      request<Version>(
        prefix(b) +
          "/plans/" +
          encodeURIComponent(plan) +
          (version ? "?version=" + encodeURIComponent(version) : ""),
        { signal },
      ),
  });
  if (data.error) return <Failure error={data.error} retry={data.refetch} />;
  const v = data.data;
  if (!v || data.isFetching) return <Loading />;
  if (edit)
    return v.latest === v.sequence ? (
      <Editor
        b={b}
        revision={v.current_revision}
        old={v}
        question={v.mode === "full" ? "price" : "shift"}
      />
    ) : (
      <Unavailable />
    );
  return <Saved b={b} v={v} />;
}
function Compare({ b, ids }: { b: Business; ids: string }) {
  const data = useQuery({
    queryKey: [b.id, "comparison", ids],
    queryFn: ({ signal }) =>
      request<Schema["Aligned"][]>(prefix(b) + "/comparisons", {
        method: "POST",
        signal,
        body: { versions: ids.split(",") },
      }),
  });
  if (data.error) return <Failure error={data.error} retry={data.refetch} />;
  return data.data ? (
    <>
      <ExportFile
        b={b}
        scope="comparison"
        revision={data.data[0].outcome?.actual.revision}
        versions={data.data.map((v) => v.id)}
      />
      <Comparison versions={data.data} />
    </>
  ) : (
    <Loading />
  );
}
export function Decisions({ b }: { b: Business }) {
  const [params] = useSearchParams();
  const plan = params.get("plan"),
    revision = params.get("base"),
    q = params.get("question"),
    ids = params.get("compare");
  return (
    <div className="decisions stack" key={params.toString()}>
      {(plan || q || ids) && (
        <Link className="link" to="/decisions">
          ← All decisions
        </Link>
      )}
      {plan ? (
        <Detail
          b={b}
          plan={plan}
          version={params.get("version")}
          edit={params.has("edit")}
        />
      ) : ids ? (
        <Compare b={b} ids={ids} />
      ) : q ? (
        revision && Object.hasOwn(questions, q) ? (
          <Editor b={b} revision={revision} question={q as Question} />
        ) : (
          <Unavailable />
        )
      ) : (
        <Home b={b} revision={revision} />
      )}
    </div>
  );
}
