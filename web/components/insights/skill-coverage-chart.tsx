"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { SkillCoverageRow } from "@/lib/api/insights";

const CHART_ACCENT = "hsl(221 83% 53%)";
const CHART_MUTED = "hsl(215 16% 40% / 0.25)";

type Props = {
  rows: SkillCoverageRow[];
  /** Screen-reader label for the figure */
  caption: string;
};

export function SkillCoverageChart({ rows, caption }: Props) {
  const chartRows = rows.slice(0, 12).map((row) => ({
    name: row.requirement.length > 28 ? `${row.requirement.slice(0, 26)}…` : row.requirement,
    fullName: row.requirement,
    coverage: row.coverage_percent,
    gap: Math.max(0, 100 - row.coverage_percent),
    opportunity_count: row.opportunity_count,
  }));

  if (chartRows.length === 0) {
    return null;
  }

  return (
    <figure className="w-full" aria-label={caption}>
      <figcaption className="sr-only">{caption}</figcaption>
      <div className="h-[min(420px,60vh)] w-full" role="img" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartRows}
            layout="vertical"
            margin={{ top: 8, right: 16, left: 8, bottom: 8 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" horizontal={false} />
            <XAxis
              type="number"
              domain={[0, 100]}
              tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
              tickFormatter={(v) => `${v}%`}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={120}
              tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 11 }}
            />
            <Tooltip
              contentStyle={{
                background: "hsl(var(--card))",
                border: "1px solid hsl(var(--border))",
                borderRadius: 8,
                color: "hsl(var(--foreground))",
              }}
              formatter={(value, key) => {
                const num = typeof value === "number" ? value : Number(value);
                if (key === "coverage" && Number.isFinite(num)) {
                  return [`${num.toFixed(1)}%`, "Your coverage"];
                }
                return [String(value ?? ""), String(key)];
              }}
              labelFormatter={(_, payload) => {
                const item = payload?.[0]?.payload as { fullName?: string } | undefined;
                return item?.fullName ?? "";
              }}
            />
            <Bar dataKey="coverage" stackId="a" fill={CHART_ACCENT} name="coverage" radius={[0, 0, 0, 0]} />
            <Bar dataKey="gap" stackId="a" fill={CHART_MUTED} name="gap" radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

type TableProps = {
  rows: SkillCoverageRow[];
};

export function SkillCoverageTable({ rows }: TableProps) {
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">No role-fit matrices yet for active opportunities.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <table className="w-full min-w-[32rem] text-left text-sm">
        <caption className="sr-only">
          Skill requirements across your active opportunities with average coverage percentage
        </caption>
        <thead className="border-b border-border bg-muted/40">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">
              Requirement
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Category
            </th>
            <th scope="col" className="px-3 py-2 font-medium text-right">
              Opportunities
            </th>
            <th scope="col" className="px-3 py-2 font-medium text-right">
              Coverage
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.requirement} className="border-b border-border last:border-0">
              <td className="px-3 py-2">{row.requirement}</td>
              <td className="px-3 py-2 text-muted-foreground">{row.category.replaceAll("_", " ")}</td>
              <td className="px-3 py-2 text-right tabular-nums">{row.opportunity_count}</td>
              <td className="px-3 py-2 text-right tabular-nums">{row.coverage_percent.toFixed(1)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}