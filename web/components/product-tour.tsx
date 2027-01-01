"use client";

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  TOUR_START_EVENT,
  TOUR_STEPS,
  loadTourCompleted,
  saveTourCompleted,
} from "@/lib/tour";

type Rect = { top: number; left: number; width: number; height: number };

function readTargetRect(target: string | undefined): Rect | null {
  if (!target) {
    return null;
  }
  const node = document.querySelector(`[data-tour="${target}"]`);
  if (!(node instanceof HTMLElement)) {
    return null;
  }
  const box = node.getBoundingClientRect();
  if (box.width < 8 || box.height < 8) {
    return null;
  }
  return {
    top: box.top,
    left: box.left,
    width: box.width,
    height: box.height,
  };
}

export function ProductTour() {
  const router = useRouter();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [index, setIndex] = useState(0);
  const [rect, setRect] = useState<Rect | null>(null);

  const step = TOUR_STEPS[index] ?? TOUR_STEPS[0];
  const last = index === TOUR_STEPS.length - 1;

  const close = useCallback(
    (completed: boolean) => {
      if (completed) {
        saveTourCompleted();
      }
      setOpen(false);
      if (pathname !== "/dashboard") {
        router.push("/dashboard");
      }
    },
    [pathname, router],
  );

  const start = useCallback(() => {
    setIndex(0);
    setOpen(true);
  }, []);

  useEffect(() => {
    if (!loadTourCompleted()) {
      const timer = window.setTimeout(() => setOpen(true), 450);
      return () => window.clearTimeout(timer);
    }
    return undefined;
  }, []);

  useEffect(() => {
    const onStart = () => start();
    window.addEventListener(TOUR_START_EVENT, onStart);
    return () => window.removeEventListener(TOUR_START_EVENT, onStart);
  }, [start]);

  useEffect(() => {
    if (!open || !step?.href || pathname === step.href) {
      return;
    }
    router.push(step.href);
  }, [open, pathname, router, step]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const update = () => setRect(readTargetRect(step?.target));
    update();
    const timer = window.setTimeout(update, 420);
    const retry = window.setTimeout(update, 900);
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      window.clearTimeout(timer);
      window.clearTimeout(retry);
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [open, pathname, step]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close, open]);

  const cardStyle = useMemo(() => {
    if (typeof window === "undefined") {
      return { top: "18%", left: 16 };
    }
    const width = Math.min(352, window.innerWidth - 32);
    if (!rect) {
      return { top: "18%", left: Math.max(16, (window.innerWidth - width) / 2) };
    }
    const below = rect.top + rect.height + 16;
    const placeBelow = below + 240 < window.innerHeight;
    const left = Math.min(Math.max(16, rect.left), window.innerWidth - width - 16);
    return {
      top: placeBelow ? below : Math.max(16, Math.min(rect.top, window.innerHeight - 260)),
      left,
    };
  }, [rect]);

  if (!open || !step) {
    return null;
  }

  if (step.href && pathname !== step.href) {
    return (
      <div className="fixed inset-0 z-50 bg-black/35" role="status" aria-live="polite">
        <p className="sr-only">Opening the next tour step</p>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      {rect ? (
        <div
          className="tour-spotlight pointer-events-none absolute rounded-lg ring-2 ring-[hsl(var(--primary))]"
          style={{
            top: rect.top - 6,
            left: rect.left - 6,
            width: rect.width + 12,
            height: rect.height + 12,
          }}
        />
      ) : (
        <div className="absolute inset-0 bg-black/45 motion-safe:animate-[fade-in_180ms_ease-out]" />
      )}
      <div
        className="tour-card absolute w-[min(22rem,calc(100vw-2rem))] rounded-lg border border-border bg-card p-4 shadow-sm"
        style={cardStyle}
      >
        <p className="text-xs font-medium uppercase tracking-[0.14em] text-muted-foreground">
          Step {index + 1} of {TOUR_STEPS.length}
        </p>
        <h2 id="tour-title" className="mt-2 text-lg font-semibold">
          {step.title}
        </h2>
        <p className="mt-2 text-sm leading-6 text-muted-foreground">{step.body}</p>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => close(true)}>
            Skip tour
          </Button>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={index === 0}
              onClick={() => setIndex((value) => Math.max(0, value - 1))}
            >
              Back
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={() => {
                if (last) {
                  close(true);
                  return;
                }
                setIndex((value) => value + 1);
              }}
            >
              {last ? "Finish" : "Next"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
