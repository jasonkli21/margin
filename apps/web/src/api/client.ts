import { initializeApp } from "firebase/app";
import {
  getAuth,
  connectAuthEmulator,
  GoogleAuthProvider,
  signInWithPopup,
  signInAnonymously,
  signOut,
  reauthenticateWithPopup,
  reauthenticateWithCredential,
  EmailAuthProvider,
  updateEmail,
  updatePassword,
  type Auth,
} from "firebase/auth";
import type { components } from "./types";
import { QueryClient } from "@tanstack/react-query";

export type Schema = components["schemas"];
export type Business = Schema["Business"];
export type Inputs = Schema["Inputs"];
export type Line = Schema["Line"];
export type Report = Schema["Report"];
export type Period = Schema["Period"];
export const cache = new QueryClient({
  defaultOptions: {
    queries: { retry: false, refetchOnWindowFocus: false, staleTime: 0 },
  },
});
let auth: Auth;
let local = false;
export async function init() {
  const config = await request<Record<string, string>>("/config");
  auth = getAuth(initializeApp(config));
  local = !!config.emulator;
  if (local)
    connectAuthEmulator(auth, "http://" + config.emulator, {
      disableWarnings: true,
    });
  return auth;
}
export async function login() {
  return local
    ? signInAnonymously(auth)
    : signInWithPopup(auth, new GoogleAuthProvider());
}
export function logout() {
  cache.clear();
  return signOut(auth);
}
export function isLocal() {
  return local;
}
export class ApiError extends Error {
  constructor(
    public code: number,
    message: string,
  ) {
    super(message);
  }
}
export async function request<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    version?: number;
    key?: string;
    signal?: AbortSignal;
    download?: string;
  } = {},
): Promise<T> {
  const { method = "GET", body, version, key, signal } = options;
  const headers = new Headers();
  const user = auth?.currentUser;
  if (path != "/config") {
    if (!user) throw new ApiError(401, "Sign in again.");
    const token = await user.getIdToken().catch(() => null);
    if (user !== auth.currentUser) throw new ApiError(401, "Session changed.");
    if (!token)
      throw new ApiError(
        503,
        "Could not refresh your session. Check your connection and retry.",
      );
    headers.set("Authorization", "Bearer " + token);
  }
  if (version !== undefined) headers.set("If-Match", '"' + version + '"');
  if (key) headers.set("Idempotency-Key", key);
  if (body && !(body instanceof FormData))
    headers.set("Content-Type", "application/json");
  const response = await fetch("/api/v1" + path, {
    method,
    signal,
    headers,
    body: body instanceof FormData ? body : JSON.stringify(body),
  });
  if (user && user !== auth.currentUser)
    throw new ApiError(401, "Session changed.");
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    if (response.status === 401 && user && user === auth.currentUser) {
      window.dispatchEvent(new Event("expired"));
      await logout();
    }
    throw new ApiError(
      response.status,
      [
        error.message || "Could not reach Margin. Try again.",
        ...(error.details || []),
      ].join(" "),
    );
  }
  if (options.download) {
    const blob = await response.blob();
    if (user !== auth.currentUser) throw new ApiError(401, "Session changed.");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = options.download;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    const ref = response.headers.get("X-Export-ID");
    if (ref)
      void request(
        path.split("/export?")[0] + "/exports/" + ref + "/completed",
        { method: "POST" },
      ).catch(() => undefined);
    return undefined as T;
  }
  const result = response.status === 204 ? undefined : await response.json();
  if (user && user !== auth.currentUser)
    throw new ApiError(401, "Session changed.");
  return result as T;
}
export const prefix = (b: Business) => "/businesses/" + b.id;
export async function periods(b: Business) {
  const result: Period[] = [];
  while (true) {
    const rows = await request<Period[]>(
      prefix(b) + "/periods?limit=120&offset=" + result.length,
    );
    result.push(...rows);
    if (rows.length < 120) return result;
  }
}
export function changed() {
  return cache.invalidateQueries();
}

// Anonymous emulator users have no reusable credential. Give only this demo
// identity a disposable password and perform a real emulator sign-in challenge.
export async function verifyAgain() {
  const user = auth.currentUser;
  if (!user) throw new Error("Sign in again.");
  if (local) {
    const email = user.email || crypto.randomUUID() + "@example.invalid";
    const password = crypto.randomUUID();
    if (!user.email) await updateEmail(user, email);
    await updatePassword(user, password);
    await reauthenticateWithCredential(
      user,
      EmailAuthProvider.credential(email, password),
    );
  } else await reauthenticateWithPopup(user, new GoogleAuthProvider());
  if (user !== auth.currentUser) throw new Error("Session changed.");
  await user.getIdToken(true);
}
