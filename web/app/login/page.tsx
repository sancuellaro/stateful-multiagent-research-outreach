"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiErrorDisplay } from "@/components/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiFetch, type MeResponse } from "@/lib/api/client";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await apiFetch<MeResponse>("/auth/login", {
        method: "POST",
        json: { email, password },
      });
      router.push("/dashboard");
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[hsl(var(--background))] px-4 py-10">
      <Card className="w-full max-w-md">
        <CardHeader className="gap-2 p-6 pb-4">
          <p className="text-xs font-medium uppercase tracking-[0.16em] text-[hsl(var(--muted-foreground))]">
            Research & Outreach Platform
          </p>
          <CardTitle className="text-2xl">Sign in</CardTitle>
          <p className="text-sm text-[hsl(var(--muted-foreground))]">
            Use the admin email and password from your local `.env`.
          </p>
        </CardHeader>
        <CardContent className="space-y-5 p-6 pt-0">
          {error ? <ApiErrorDisplay error={error} /> : null}
          <form className="space-y-4" onSubmit={onSubmit}>
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="admin@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                placeholder="Password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            <Button type="submit" disabled={loading} className="w-full">
              {loading ? "Signing in…" : "Sign in"}
            </Button>
          </form>
          <p className="text-sm text-[hsl(var(--muted-foreground))]">
            No account?{" "}
            <Link href="/register" className="text-[hsl(var(--primary))] underline">
              Register
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
