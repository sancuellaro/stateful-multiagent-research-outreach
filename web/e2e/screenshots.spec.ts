import { test } from "@playwright/test";
import path from "node:path";

const routes = ["/insights", "/interviews"] as const;
const viewports = [
  { name: "desktop", width: 1440, height: 900 },
  { name: "mobile", width: 390, height: 844 },
] as const;

const outDir = path.join(__dirname, "..", "..", "docs", "screens");

function routeSlug(route: (typeof routes)[number]): string {
  return route.slice(1);
}

for (const theme of ["light", "dark"] as const) {
  for (const vp of viewports) {
    for (const route of routes) {
      test(`screenshot ${route} ${vp.name} ${theme}`, async ({ page }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.addInitScript((mode: string) => {
          localStorage.setItem("rop-theme", mode);
          document.documentElement.classList.toggle("dark", mode === "dark");
        }, theme);
        await page.goto(route, { waitUntil: "networkidle" });
        await page.waitForTimeout(400);
        const file = path.join(outDir, `p40-${routeSlug(route)}-${vp.name}-${theme}.png`);
        await page.screenshot({ path: file, fullPage: true });
      });
    }
  }
}