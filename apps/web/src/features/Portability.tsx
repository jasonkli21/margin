import { useState } from "react";
import { Download } from "lucide-react";
import {
  type Business,
  type Schema,
  logout,
  prefix,
  request,
  verifyAgain,
} from "../api/client";
import { Failure, Modal, useTask } from "../ui";

export function ExportFile({
  b,
  scope,
  versions,
  revision,
  review,
}: {
  b: Business;
  scope: "account" | "comparison" | "statement" | "workspace";
  versions?: string[];
  revision?: string;
  review?: string;
}) {
  const task = useTask();
  const name = scope === "account" ? "account ZIP" : scope + " CSV";
  function prepare() {
    return task.run(async () => {
      const params = new URLSearchParams({ scope });
      for (const id of versions ?? []) params.append("versions", id);
      if (revision) params.set("revision", revision);
      if (scope === "comparison" && !revision && !review)
        params.set("waiting", "true");
      if (review) params.set("review", review);
      await request(prefix(b) + "/export?" + params, {
        download: "margin-" + scope + (scope === "account" ? ".zip" : ".csv"),
      });
    });
  }
  return (
    <div>
      <button disabled={task.busy} onClick={prepare}>
        <Download size={15} />
        {task.busy ? "Preparing…" : "Download " + name}
      </button>
      <Failure error={task.error} />
    </div>
  );
}

function Verify() {
  const task = useTask();
  const [done, set] = useState(false);
  return (
    <div>
      <button
        disabled={task.busy}
        onClick={() =>
          task.run(async () => {
            set(false);
            await verifyAgain();
            set(true);
          })
        }
      >
        Verify sign-in
      </button>
      {done && (
        <small role="status">
          Verified. Choose the action you want to take.
        </small>
      )}
      <Failure error={task.error} />
    </div>
  );
}

function Close({ b, cancel }: { b: Business; cancel: () => void }) {
  const task = useTask();
  const [name, set] = useState("");
  const [key] = useState(() => crypto.randomUUID());
  return (
    <Modal
      title="Close this account?"
      close={() => {
        if (!task.busy) cancel();
      }}
    >
      <div className="stack">
        <p>
          You will immediately lose access to {b.name}, including all
          statements, decisions, forecasts, cash schedules and menu records.
          This cannot be undone. Download your account first.
        </p>
        <p>
          We aim to purge active data and remove the sign-in identity within
          seven days. Backup copies can remain longer. Provider expiry is
          unverified. A deletion record stays to prevent restored access.
        </p>
        <Verify />
        <label>
          Type the restaurant name to confirm
          <input
            autoComplete="off"
            value={name}
            onChange={(e) => set(e.target.value)}
          />
        </label>
        <Failure error={task.error} />
        <div className="actions">
          <button disabled={task.busy} onClick={cancel}>
            Cancel
          </button>
          <button
            className="danger"
            disabled={name !== b.name || task.busy}
            onClick={() =>
              task.run(async () => {
                const result = await request<Schema["Receipt"]>(prefix(b), {
                  method: "DELETE",
                  body: { name },
                  key,
                });
                window.dispatchEvent(
                  new CustomEvent("closed", { detail: result.receipt }),
                );
                await logout();
              })
            }
          >
            Permanently close account
          </button>
        </div>
      </div>
    </Modal>
  );
}
export function Account({ b }: { b: Business }) {
  const [open, set] = useState(false);
  return (
    <section className="card panel stack">
      <h2>Your data</h2>
      <p>
        Keep a copy of settings, saved drafts, published statements, decisions,
        reviews and all Forecast and Menu versions. Store this private archive
        securely. Export and closure require a recent sign-in.
      </p>
      <div className="actions">
        <Verify />
        <ExportFile b={b} scope="account" />
      </div>
      <div className="spread source">
        <div>
          <h3>Close account</h3>
          <small>Remove this restaurant and its owner account.</small>
        </div>
        <button className="danger" onClick={() => set(true)}>
          Review closure
        </button>
      </div>
      {open && <Close b={b} cancel={() => set(false)} />}
    </section>
  );
}
