import { useEffect, useRef } from "react";
import { useBlocker } from "react-router-dom";
import { Modal } from "../ui";

// Router transitions include Back and Forward. Reload and sign-out have
// separate browser boundaries. Forced identity loss must always clear the form.
export function useEditGuard(dirty: boolean, busy: boolean) {
  const done = useRef(false);
  const blocker = useBlocker(() => (busy || dirty) && !done.current);
  useEffect(() => {
    function unload(event: BeforeUnloadEvent) {
      if ((busy || dirty) && !done.current) event.preventDefault();
    }
    function signOut(event: Event) {
      if (
        !done.current &&
        (busy ||
          (dirty && !window.confirm("Discard unsaved changes and sign out?")))
      )
        event.preventDefault();
    }
    window.addEventListener("beforeunload", unload);
    window.addEventListener("before-sign-out", signOut);
    return () => {
      window.removeEventListener("beforeunload", unload);
      window.removeEventListener("before-sign-out", signOut);
    };
  }, [dirty, busy]);
  const dialog = blocker.state === "blocked" && (
    <Modal
      title={busy ? "Request in progress" : "Discard unsaved changes?"}
      close={() => blocker.reset()}
    >
      <p>
        {busy
          ? "Wait for the request to finish before leaving."
          : "Your changes are only in this tab."}
      </p>
      <div className="actions">
        <button onClick={() => blocker.reset()}>Keep editing</button>
        <button
          className="danger"
          disabled={busy}
          onClick={() => blocker.proceed()}
        >
          Discard and leave
        </button>
      </div>
    </Modal>
  );
  return { done, dialog };
}
