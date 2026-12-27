import { type ReactNode, useState } from "react";
import { X, ChevronDown, AlertCircle } from "lucide-react";
import * as Dialog from "@radix-ui/react-dialog";
import { ApiError, type Inputs } from "./api/client";

export function money(value: string | null | undefined, sign = false) {
  if (value == null) return "—";
  const raw = value.replace(/^-/, "").padStart(3, "0");
  const frac = raw.slice(-2);
  return (
    (value.startsWith("-") ? "−" : sign && value !== "0" ? "+" : "") +
    "$" +
    BigInt(raw.slice(0, -2)).toLocaleString("en-US") +
    (frac === "00" ? "" : "." + frac)
  );
}
export function percent(
  value: string | null,
  points = false,
  signed = false,
  precision = 1,
) {
  if (value == null) return "—";
  return (
    new Intl.NumberFormat("en-US", {
      maximumFractionDigits: precision,
      minimumFractionDigits: precision,
      signDisplay: signed ? "exceptZero" : "auto",
    }).format(value as Intl.StringNumericLiteral) + (points ? " pp" : "%")
  );
}
export function month(value: string, short = false) {
  return new Date(value + "-01T12:00:00Z").toLocaleString("en-US", {
    timeZone: "UTC",
    month: short ? "short" : "long",
    year: short ? undefined : "numeric",
  });
}
export function shift(value: string, amount: number) {
  const d = new Date(value + "-01T12:00:00Z");
  d.setUTCMonth(d.getUTCMonth() + amount);
  return d.toISOString().slice(0, 7);
}
export function Loading() {
  return (
    <div role="status" className="empty">
      Loading…
    </div>
  );
}
export function Failure({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  if (!error) return null;
  const stale =
    error instanceof ApiError && [404, 409, 412].includes(error.code);
  return (
    <div role="alert" className="error">
      <AlertCircle size={18} />
      <span>
        {error instanceof Error ? error.message : "Something went wrong."}
      </span>
      {stale ? (
        <button type="button" onClick={() => location.reload()}>
          Reload saved version
        </button>
      ) : (
        retry && (
          <button type="button" onClick={retry}>
            Try again
          </button>
        )
      )}
    </div>
  );
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const [trigger] = useState(() => document.activeElement);
  return (
    <Dialog.Root
      open
      onOpenChange={(o) => {
        if (!o) close();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content
          className="modal"
          aria-describedby={undefined}
          onCloseAutoFocus={(event) => {
            if (trigger instanceof HTMLElement && trigger.isConnected) {
              event.preventDefault();
              trigger.focus();
            }
          }}
        >
          <div className="spread">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close aria-label="Close" className="plain">
              <X size={20} />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function Select({
  label,
  value,
  options,
  onChange,
  icon,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (s: string) => void;
  icon?: ReactNode;
}) {
  return (
    <label className="select">
      {icon}
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {Object.entries(options).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
      <ChevronDown size={15} />
    </label>
  );
}
export function Basis({
  value,
  onChange,
}: {
  value: Inputs["basis"];
  onChange: (b: Inputs["basis"]) => void;
}) {
  return (
    <label>
      Reporting basis
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as Inputs["basis"])}
      >
        <option value="unknown">Unknown</option>
        <option value="cash">Cash</option>
        <option value="accrual">Accrual</option>
      </select>
    </label>
  );
}
export function useTask() {
  const [busy, set] = useState(false);
  const [error, fail] = useState<unknown>();
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    set(true);
    fail(undefined);
    try {
      await fn();
    } catch (e) {
      fail(e);
    } finally {
      set(false);
    }
  }
  return { busy, error, run };
}
