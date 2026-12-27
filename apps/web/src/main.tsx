import "@fontsource-variable/inter";
import "./style.css";
import { createRoot } from "react-dom/client";
import { useEffect, useState, lazy, Suspense } from "react";
import {
  createBrowserRouter,
  RouterProvider,
  NavLink,
  Routes,
  Route,
  Navigate,
  useNavigate,
  useLocation,
} from "react-router-dom";
import { useQuery, QueryClientProvider } from "@tanstack/react-query";
import {
  LayoutDashboard,
  ChartNoAxesCombined,
  Utensils,
  GitFork,
  Files,
  Settings2,
  LogOut,
  ArrowRight,
  Store,
} from "lucide-react";
import {
  init,
  login,
  logout,
  cache,
  request,
  isLocal,
  type Business,
} from "./api/client";
import { Failure, Loading, Modal, useTask } from "./ui";
import { Overview, Sample } from "./features/Overview";
import { Settings, Setup } from "./features/Settings";
import { Statements } from "./features/Statements";
const Workspace = lazy(() => import("./features/workspace/Workspace"));
const Editor = lazy(() =>
  import("./features/Editor").then(({ Editor }) => ({ default: Editor })),
);

const Decisions = lazy(() =>
  import("./features/decisions/Decisions").then(({ Decisions }) => ({
    default: Decisions,
  })),
);
function Shell() {
  const [user, setUser] = useState<string | null>();
  const [receipt, setReceipt] = useState<string>();
  const [expired, setExpired] = useState(false);
  const [access, setAccess] = useState(false);
  const [failed, setFailed] = useState<unknown>();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const screen = pathname + search;
  const task = useTask();
  useEffect(() => {
    let unsubscribe: undefined | (() => void);
    const closed = (e: Event) => {
      setReceipt((e as CustomEvent<string>).detail);
      navigate("/", { replace: true });
    };
    window.addEventListener("closed", closed);
    const end = () => {
      setExpired(true);
      setAccess(true);
    };
    window.addEventListener("expired", end);
    init()
      .then((auth) => {
        unsubscribe = auth.onAuthStateChanged((u) => {
          cache.clear();
          setUser(u?.uid ?? null);
        });
      })
      .catch(setFailed);
    return () => {
      unsubscribe?.();
      window.removeEventListener("closed", closed);
      window.removeEventListener("expired", end);
    };
  }, [navigate]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [screen]);
  const me = useQuery({
    queryKey: ["me", user],
    queryFn: () => request<Business | null>("/me"),
    enabled: !!user,
  });
  if (failed) return <Failure error={failed} retry={() => location.reload()} />;
  if (user === undefined || (user && me.isLoading)) return <Loading />;
  const business = me.data;
  const start = () => setAccess(true);
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header>
        <div className="wrap bar">
          <NavLink to="/" className="brand" aria-label="Margin home">
            <svg
              width="32"
              height="32"
              viewBox="0 0 32 32"
              fill="currentColor"
              aria-hidden="true"
            >
              <path d="M1 27 9 5h6L7 27zm9 0 8-22h6l-8 22zm9 0 6.5-18L31 27z" />
            </svg>
            Margin
          </NavLink>
          {(business || !user) && (
            <nav aria-label="Main">
              {[
                ["/", "Overview", LayoutDashboard],
                ["/statements", "Statements", Files],
                ...(business
                  ? [
                      ["/decisions", "Decisions", GitFork] as const,
                      ["/forecast", "Forecast", ChartNoAxesCombined] as const,
                      ["/menu", "Menu", Utensils] as const,
                      ["/settings", "Settings", Settings2] as const,
                    ]
                  : []),
              ].map(([path, name, Icon]) => (
                <NavLink
                  key={String(path)}
                  to={String(path)}
                  end={path === "/"}
                >
                  <Icon size={17} />
                  {String(name)}
                </NavLink>
              ))}
            </nav>
          )}
          <div className="actions ml-auto">
            {!user ? (
              <>
                <span className="sample">Sample data</span>
                <button className="primary" onClick={start}>
                  Start my restaurant <ArrowRight size={16} />
                </button>
              </>
            ) : (
              <>
                {business && (
                  <span className="shop">
                    <Store size={16} />
                    {business.name}
                  </span>
                )}
                <button
                  className="plain"
                  title="Sign out"
                  aria-label="Sign out"
                  onClick={() => {
                    const event = new Event("before-sign-out", {
                      cancelable: true,
                    });
                    if (window.dispatchEvent(event))
                      void logout().then(() => navigate("/"));
                  }}
                >
                  <LogOut size={18} />
                </button>
              </>
            )}
          </div>
        </div>
      </header>
      <main className="wrap" id="main" tabIndex={-1}>
        {!user ? (
          <>
            {receipt && (
              <div className="note" role="status">
                Account closed. Purge requested. Keep your receipt · {receipt}
              </div>
            )}
            <Sample start={start} />
          </>
        ) : me.error && !business ? (
          <Failure error={me.error} retry={me.refetch} />
        ) : !business ? (
          <Setup />
        ) : (
          <Routes key={business.id}>
            {["/forecast", "/menu"].map((path) => (
              <Route
                key={path}
                path={path}
                element={
                  <Suspense fallback={<Loading />}>
                    <Workspace b={business} />
                  </Suspense>
                }
              />
            ))}
            <Route
              path="/decisions"
              element={
                <Suspense fallback={<Loading />}>
                  <Decisions b={business} />
                </Suspense>
              }
            />
            <Route path="/" element={<Overview b={business} />} />
            <Route path="/statements" element={<Statements b={business} />} />
            <Route
              path="/statements/:id"
              element={
                <Suspense fallback={<Loading />}>
                  <Editor b={business} />
                </Suspense>
              }
            />
            <Route path="/settings" element={<Settings b={business} />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        )}
      </main>
      {access && (
        <Modal
          title={expired ? "Session expired" : "Start my restaurant"}
          close={() => setAccess(false)}
        >
          <p>
            {expired
              ? "Please sign in again to reopen your saved work."
              : "Start with a blank workspace. Sample statements stay separate."}
          </p>
          {isLocal() && (
            <p className="note">
              Local emulator · Use synthetic data only. Signing out ends this
              temporary identity.
            </p>
          )}
          <Failure error={task.error} />
          <button
            disabled={task.busy}
            className="primary"
            onClick={() =>
              task.run(async () => {
                await login();
                setReceipt(undefined);
                setAccess(false);
                setExpired(false);
                navigate("/");
              })
            }
          >
            {isLocal() ? "Continue locally" : "Continue with Google"}{" "}
            <ArrowRight size={16} />
          </button>
        </Modal>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={cache}>
    <RouterProvider
      router={createBrowserRouter([{ path: "*", element: <Shell /> }])}
    />
  </QueryClientProvider>,
);
