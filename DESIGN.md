# Design system — Research & Outreach Platform

Editorial-grade multi-tenant SaaS UI. Neutral surfaces, one accent, WCAG AA contrast in light and dark modes. No neon gradients, glassmorphism, or decorative blobs.

## Aesthetic

- **Surfaces:** slate/zinc neutrals (`--surface`, `--background`, `--border`).
- **Accent:** single crisp blue (`--accent`) for primary actions and focus rings only.
- **Modes:** light default; dark via `class="dark"` on `<html>` (system preference respected).

## Typography

- **UI sans:** Geist Sans via `next/font` (fallback: system-ui).
- **Mono:** Geist Mono for request IDs, hashes, run IDs, code.
- **Scale:** `text-xs` (12) · `text-sm` (14) · `text-base` (16) · `text-lg` (18) · `text-xl` (20) · `text-2xl` (24).
- **Weights:** 400 body · 500 labels · 600 headings · 700 product title.
- **Line height:** 1.5 body · 1.25 headings.

## Tokens (CSS variables)

Semantic tokens in `web/app/globals.css` mapped into Tailwind v4 `@theme`:

| Token | Use |
|-------|-----|
| `--background` | Page canvas |
| `--surface` | Cards, sidebar |
| `--border` | Dividers |
| `--foreground` | Primary text |
| `--muted-foreground` | Secondary text |
| `--accent` | Primary CTA |
| `--success` | Verified / met |
| `--warning` | Draft / pending |
| `--danger` | Blocked / failed |

Spacing: 4px base (`1` = 4px). Radius: `sm` 6px · `md` 8px · `lg` 12px. Shadow: subtle `shadow-sm` on elevated cards only.

## Status badges (shared)

| Status | Color | Meaning |
|--------|-------|---------|
| `verified` | success | Evidence or verifier pass |
| `draft` | warning | Unapproved artifact |
| `blocked` | danger | Verifier blocked |
| `pending` | warning | Awaiting human approval |
| `running` | accent | Agent run in progress |
| `failed` | danger | Run or step failed |

## Shell layout

- **Sidebar (≥768px):** collapsible 288px / 64px icon rail; labels plus a one-line hint; workspace context in top bar.
- **&lt;768px:** drawer from top bar menu; min width 360px.
- **Top bar:** workspace name, usage hint (real API only), theme toggle, user menu.
- **Content:** max-width 1280px, padding 16–24px.

## Shared components

`PageHeader`, `EmptyState`, `ErrorState` (with `request_id`), `LoadingSkeleton`, `StatusBadge`, `ConfirmDialog` — live under `web/components/`.

## Product copy

UI product name: **Research & Outreach Platform**. Never use “job hunting”, “career”, or employer names in chrome.