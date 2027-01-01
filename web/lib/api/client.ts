import type { paths } from "@/lib/api/schema";
import { getCsrfToken } from "@/lib/csrf";
import { ApiError, detailMessage } from "@/lib/api/errors";

type JsonBody = Record<string, unknown> | unknown[] | string | number | boolean | null;

const API_PREFIX = "/api";
const ORIGIN = typeof window !== "undefined" ? window.location.origin : "http://localhost:3000";

let refreshPromise: Promise<void> | null = null;

async function refreshSession(): Promise<void> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const headers = new Headers({
        "X-CSRF-Token": getCsrfToken(),
        Origin: ORIGIN,
      });
      const res = await fetch(`${API_PREFIX}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers,
      });
      if (!res.ok) {
        throw new ApiError("Session expired", res.status, res.headers.get("X-Request-ID"));
      }
    })().finally(() => {
      refreshPromise = null;
    });
  }
  await refreshPromise;
}

async function parseJson<T>(res: Response): Promise<T> {
  const text = await res.text();
  if (!text) {
    return undefined as T;
  }
  return JSON.parse(text) as T;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit & { json?: JsonBody } = {},
  retry = true,
): Promise<T> {
  const url = path.startsWith("http") ? path : `${API_PREFIX}${path}`;
  const headers = new Headers(init.headers);
  const method = (init.method ?? "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    headers.set("X-CSRF-Token", getCsrfToken());
    headers.set("Origin", ORIGIN);
  }
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  const { json, ...rest } = init;
  const res = await fetch(url, {
    ...rest,
    method,
    credentials: "include",
    headers,
    body: json !== undefined ? JSON.stringify(json) : init.body,
  });

  if (res.status === 401 && retry && !path.includes("/auth/refresh")) {
    await refreshSession();
    return apiFetch<T>(path, init, false);
  }

  const requestId = res.headers.get("X-Request-ID");
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await parseJson(res.clone());
    } catch {
      body = null;
    }
    throw new ApiError(detailMessage(body), res.status, requestId);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return parseJson<T>(res);
}

export async function apiUpload<T>(path: string, formData: FormData, retry = true): Promise<T> {
  const url = `${API_PREFIX}${path}`;
  const headers = new Headers({
    "X-CSRF-Token": getCsrfToken(),
    Origin: ORIGIN,
  });
  const res = await fetch(url, { method: "POST", credentials: "include", headers, body: formData });
  if (res.status === 401 && retry) {
    await refreshSession();
    return apiUpload<T>(path, formData, false);
  }
  const requestId = res.headers.get("X-Request-ID");
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await parseJson(res.clone());
    } catch {
      body = null;
    }
    throw new ApiError(detailMessage(body), res.status, requestId);
  }
  return parseJson<T>(res);
}

export type LoginBody = paths["/auth/login"]["post"]["requestBody"]["content"]["application/json"];
export type RegisterBody =
  paths["/auth/register"]["post"]["requestBody"]["content"]["application/json"];
export type MeResponse =
  paths["/auth/me"]["get"]["responses"]["200"]["content"]["application/json"];
export type EvidenceResponse =
  paths["/imports/{import_id}/evidences"]["get"]["responses"]["200"]["content"]["application/json"][number];
export type DocumentImportResponse =
  paths["/imports/{import_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type EvidenceReviewBody =
  paths["/evidences/{evidence_id}/review"]["post"]["requestBody"]["content"]["application/json"];
export type KnowledgeDocResponse =
  paths["/knowledge/docs/{doc_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type KnowledgeSearchBody =
  paths["/knowledge/search"]["post"]["requestBody"]["content"]["application/json"];
export type KnowledgeSearchResponse =
  paths["/knowledge/search"]["post"]["responses"]["200"]["content"]["application/json"];
export type VaultSecretList =
  paths["/vault/secrets"]["get"]["responses"]["200"]["content"]["application/json"];
export type VaultSecretCreate =
  paths["/vault/secrets"]["post"]["requestBody"]["content"]["application/json"];