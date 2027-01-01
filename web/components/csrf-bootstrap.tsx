"use client";

import { useEffect } from "react";

import { getCsrfToken } from "@/lib/csrf";

/** Ensures a CSRF cookie exists before the first unsafe API call. */
export function CsrfBootstrap() {
  useEffect(() => {
    getCsrfToken();
  }, []);
  return null;
}