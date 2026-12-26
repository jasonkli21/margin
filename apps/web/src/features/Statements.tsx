import { useState, type FormEvent } from "react";
import { Link, useSearchParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { Plus, Download, FileText, Upload } from "lucide-react";
import {
  type Period,
  type Business,
  type Schema,
  changed,
  periods,
  prefix,
  request,
} from "../api/client";
import {
  Basis,
  Failure,
  Loading,
  Modal,
  money,
  month,
  shift,
  useTask,
} from "../ui";

export function Statements({ b }: { b: Business }) {
  const query = useQuery({
    queryKey: [b.id, "periods"],
    queryFn: () => periods(b),
  });
  if (query.error) return <Failure error={query.error} retry={query.refetch} />;
  if (!query.data) return <Loading />;
  return <Start b={b} items={query.data} />;
}
export function PeriodList({ items }: { items: Period[] }) {
  const table = useReactTable({
    data: items,
    columns: [{ accessorKey: "month" }],
    getCoreRowModel: getCoreRowModel(),
  });
  return (
    <section className="card panel">
      <h2>Monthly statements</h2>
      {table.getRowModel().rows.map(({ original: p }) => (
        <div key={p.month} className="period">
          <div className="spread">
            <h3>{month(p.month)}</h3>
            <div className="actions">
              {p.draft && (
                <Link className="button" to={"/statements/" + p.draft}>
                  Resume draft
                </Link>
              )}
              {p.current && (
                <Link className="link" to={"/?revision=" + p.current}>
                  Published · v{p.history.length}
                </Link>
              )}
            </div>
          </div>
          {p.draft_expiry && (
            <p className="note">
              Draft expires {new Date(p.draft_expiry).toLocaleString()}. Resume
              and save it to keep it for another 30 days.
            </p>
          )}
          {p.current && (
            <small>
              {p.basis} basis · Operating profit {money(p.profit)}
            </small>
          )}
          {p.history.length > 1 && (
            <details>
              <summary>Revision history</summary>
              {p.history.slice(1).map((id, i) => (
                <Link className="button" key={id} to={"/?revision=" + id}>
                  Superseded · v{p.history.length - i - 1}
                </Link>
              ))}
            </details>
          )}
        </div>
      ))}
    </section>
  );
}

export function Start({
  b,
  items,
  correction,
  close,
}: {
  b: Business;
  items: Period[];
  correction?: Period;
  close?: () => void;
}) {
  const [params] = useSearchParams();
  const target = params.get("month") || "";
  const requested = /^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(target) ? target : "";
  const [active, set] = useState(!!correction || !!requested);
  const [csv, upload] = useState(false);
  const today = new Intl.DateTimeFormat("sv-SE", {
    timeZone: b.zone,
    year: "numeric",
    month: "2-digit",
  }).format();
  const [date, select] = useState(
    correction?.month || requested || shift(today, -1),
  );
  const [basis, change] = useState(b.basis);
  const current = items.find((p) => p.month === date);
  const navigate = useNavigate();
  const task = useTask();
  const [key, reset] = useState(crypto.randomUUID());
  const [duplicate, setDuplicate] = useState<string>();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    void task.run(async () => {
      const base = current?.current || null;
      if (base) form.set("base", base);
      if (current?.draft) form.set("replace", current.draft);
      form.set("month", date);
      form.set("basis", basis);
      const result = await request<Schema["Created"]>(prefix(b) + "/drafts", {
        method: "POST",
        key,
        version: current?.draft_version ?? undefined,
        body: csv
          ? form
          : {
              month: date,
              base,
              inputs: { basis, convention: "magnitudes", lines: [] },
            },
      });
      if (result.duplicate_revision) {
        setDuplicate(result.duplicate_revision);
        return;
      }
      if (result.draft) {
        await changed();
        navigate("/statements/" + result.draft.id, {
          state: { repeated: result.repeated },
        });
      }
    });
  }
  return (
    <>
      {!correction && (
        <>
          <div className="heading">
            <h1>Statements</h1>
            <button className="primary" onClick={() => set(true)}>
              <Plus size={17} />
              New statement
            </button>
          </div>
          {items.length ? (
            <PeriodList items={items} />
          ) : (
            <section className="card empty">
              <FileText />
              <h2>Add your first month</h2>
              <p>
                Find last month’s profit and loss report in your accounting
                software or ask your bookkeeper for a monthly statement. Publish
                it, save a decision, then review it when the target month
                closes.
              </p>
              <div className="actions">
                <button
                  onClick={() => {
                    upload(false);
                    set(true);
                  }}
                >
                  Enter manually
                </button>
                <button
                  onClick={() => {
                    upload(true);
                    set(true);
                  }}
                >
                  <Upload size={16} />
                  Import CSV
                </button>
              </div>
            </section>
          )}
          <p>
            <a className="link" download href="/template.csv">
              <Download size={16} />
              Download CSV template
            </a>
          </p>
        </>
      )}
      {active && (
        <Modal
          close={() => {
            if (!task.busy) {
              setDuplicate(undefined);
              reset(crypto.randomUUID());
              set(false);
              close?.();
            }
          }}
          title={correction ? "Correct " + month(date) : "New statement"}
        >
          <form
            onSubmit={submit}
            onChange={() => {
              reset(crypto.randomUUID());
              setDuplicate(undefined);
            }}
            className="stack"
          >
            <div className="segments">
              {[false, true].map((mode) => (
                <button
                  key={String(mode)}
                  type="button"
                  aria-pressed={mode === csv}
                  onClick={() => {
                    upload(mode);
                    setDuplicate(undefined);
                    reset(crypto.randomUUID());
                  }}
                >
                  {mode
                    ? "Import CSV"
                    : current?.current
                      ? "Copy published version"
                      : "Manual entry"}
                </button>
              ))}
            </div>
            <div className="fields">
              <label>
                Statement month
                <input
                  required
                  type="month"
                  disabled={!!correction}
                  value={date}
                  onChange={(e) => select(e.target.value)}
                />
              </label>
              {(!current?.current || csv) && (
                <Basis value={basis} onChange={change} />
              )}
            </div>
            {current?.current && (
              <div className="note">
                Correction of v{current.history.length}. The original remains
                available in history.
              </div>
            )}
            {csv && (
              <>
                <small>
                  One UTF-8 file, up to 2 MiB and 2,000 rows. Use flat account
                  rows, USD with up to two decimals. Exclude headings and totals
                  in review. No personal data or credentials.
                </small>
                <a className="link" download href="/template.csv">
                  Download template
                </a>
                <label>
                  CSV file
                  <input
                    type="file"
                    required
                    accept=".csv,text/csv"
                    name="file"
                  />
                </label>
                <label>
                  Source signs
                  <select required name="convention" defaultValue="">
                    <option value="">Choose a convention</option>
                    <option value="magnitudes">
                      Expenses positive · credits negative
                    </option>
                    <option value="signed">
                      Expenses negative · credits positive
                    </option>
                  </select>
                </label>
                <details>
                  <summary>Map custom column names</summary>
                  <div className="fields">
                    {["label", "amount", "account_key", "category"].map((k) => (
                      <label key={k}>
                        {k}
                        <input name={k} defaultValue={k} />
                      </label>
                    ))}
                  </div>
                </details>
                {current?.draft && (
                  <label className="check">
                    <input
                      key={[date, current.draft, current.draft_version].join(
                        "/",
                      )}
                      type="checkbox"
                      required
                    />
                    Replace this saved draft and all its edits with the new
                    file.
                  </label>
                )}
              </>
            )}
            {!csv && current?.draft && (
              <Link className="link" to={"/statements/" + current.draft}>
                Resume existing draft
              </Link>
            )}
            <Failure error={task.error} />
            {duplicate && (
              <Link className="link" to={"/?revision=" + duplicate}>
                Already imported. Review the published statement.
              </Link>
            )}
            <button
              className="primary"
              disabled={task.busy || (!csv && !!current?.draft)}
            >
              {csv
                ? current?.draft
                  ? "Replace draft"
                  : "Review CSV"
                : current?.current
                  ? "Start correction"
                  : "Create draft"}
            </button>
          </form>
        </Modal>
      )}
    </>
  );
}
