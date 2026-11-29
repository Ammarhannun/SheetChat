// Shared helpers. Everything here describes or formats real plans and results;
// nothing invents an answer.

export const METRIC_WORDS = {
  sum: "Total",
  mean: "Average",
  count_rows: "Count of rows",
};
export const KIND_WORDS = { text: "words", number: "numbers", date: "dates" };

export const fmt = (v) =>
  v == null
    ? "—"
    : typeof v === "number"
      ? v.toLocaleString(undefined, { maximumFractionDigits: 6 })
      : String(v).replace(/T00:00:00(\.000)?Z?$/, "");

export const dateTimeLabel = (v) =>
  new Date(v).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });

export const dayLabel = (iso) =>
  new Date(iso + "T00:00:00Z").toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

export const shiftDay = (iso, days) =>
  new Date(new Date(iso + "T00:00:00Z").getTime() + days * 86400000)
    .toISOString()
    .slice(0, 10);

export const capitalise = (s) =>
  s ? s.charAt(0).toUpperCase() + s.slice(1) : s;

export async function api(path, body, signal) {
  const response = await fetch(
    `/api${path}`,
    body === undefined
      ? { signal }
      : {
          method: "POST",
          signal,
          headers: {
            "Content-Type": "application/json",
            "X-Data-Explorer": "local-interface",
          },
          body: JSON.stringify(body),
        },
  );
  const data = await response.json();
  if (!response.ok)
    throw new Error(data.error || "Something went wrong. Please try again.");
  return data;
}

const kindOf = (columns, name) => columns.find((c) => c.name === name)?.kind;

// Everyday wording for each condition in a plan.
export function describeConditions(filters, columns) {
  const parts = [];
  const byColumn = filters.reduce(
    (acc, f) => ({ ...acc, [f.column]: [...(acc[f.column] || []), f] }),
    {},
  );
  for (const [column, list] of Object.entries(byColumn)) {
    const isDate = kindOf(columns, column) === "date";
    const from = list.find((f) => f.operator === "gte")?.value;
    const before = list.find((f) => f.operator === "lt")?.value;
    if (isDate && from && before && list.length === 2) {
      parts.push(
        `${column} from ${dayLabel(from)} to ${dayLabel(shiftDay(before, -1))}`,
      );
      continue;
    }
    for (const f of list) {
      const value =
        isDate && /^\d{4}-\d{2}-\d{2}$/.test(f.value)
          ? dayLabel(f.value)
          : kindOf(columns, column) === "number"
            ? f.value
            : `“${f.value}”`;
      parts.push(
        f.operator === "eq"
          ? `${column} is ${value}`
          : f.operator === "gte"
            ? `${column} is ${isDate ? "on or after" : "at least"} ${value}`
            : `${column} is ${isDate ? "before" : "less than"} ${value}`,
      );
    }
  }
  return parts;
}

// One sentence describing exactly what the engine will do.
export function describePlan(plan, columns) {
  const what =
    plan.metric === "count_rows"
      ? "Count the rows"
      : `${plan.metric === "sum" ? "Add up" : "Average"} ${plan.measure}`;
  const per = plan.group_by ? ` for each ${plan.group_by}` : " across all rows";
  const where = describeConditions(plan.filters, columns);
  return `${what}${per}${where.length ? `, only where ${where.join(" and ")}` : ""}.`;
}

// Short title in the style of the suggested questions.
export function planTitle(plan, columns) {
  const what =
    plan.metric === "count_rows"
      ? "Count records"
      : `${plan.metric === "sum" ? "Total" : "Average"} ${(plan.measure || "").toLowerCase()}`;
  const per = plan.group_by ? ` by ${plan.group_by.toLowerCase()}` : " overall";
  const where = describeConditions(plan.filters, columns);
  return `${what}${per}${where.length ? `, where ${where.join(" and ")}` : ""}`;
}

export function samePlan(a, b) {
  if (!a || !b) return false;
  const pick = (p) =>
    JSON.stringify([p.metric, p.measure, p.group_by, p.chart, p.filters]);
  return pick(a) === pick(b);
}

// A plain-language headline computed from the saved result rows.
export function answerHeadline(plan, rows) {
  if (!rows.length)
    return {
      lead: "No rows matched your settings.",
      detail:
        "Nothing in the file fits all of these conditions together. Try wider dates or remove a condition.",
    };
  const subject =
    plan.metric === "count_rows"
      ? "number of rows"
      : `${plan.metric === "sum" ? "total" : "average"} ${(plan.measure || "").toLowerCase()}`;
  if (!plan.group_by) {
    const value = rows[0].value;
    return value == null
      ? { lead: `There is no ${subject} to show.`, detail: "" }
      : { lead: `The ${subject} is ${fmt(value)}.`, detail: "" };
  }
  const name = (r) => (r.group == null ? "(empty)" : fmt(r.group));
  const valued = rows.filter((r) => r.value != null);
  if (!valued.length)
    return { lead: `No ${plan.group_by} has a value to show.`, detail: "" };
  const sorted = [...valued].sort((a, b) => b.value - a.value);
  const top = sorted.filter((r) => r.value === sorted[0].value);
  const bottom = sorted.filter((r) => r.value === sorted.at(-1).value);
  const list = (items) =>
    items.length > 3 ? `${items.length} groups` : items.map(name).join(" and ");
  if (top.length === sorted.length)
    return {
      lead:
        plan.metric === "count_rows"
          ? `${list(top)} ${top.length > 1 ? "each have" : "has"} ${fmt(sorted[0].value)} rows.`
          : `${list(top)} ${top.length > 1 ? "all have" : "has"} ${plan.metric === "mean" ? "an" : "a"} ${subject} of ${fmt(sorted[0].value)}.`,
      detail: "",
    };
  return {
    lead: `${list(top)} ${top.length > 1 ? "share" : "has"} the highest ${subject}: ${fmt(sorted[0].value)}.`,
    detail: `${list(bottom)} ${bottom.length > 1 ? "share" : "has"} the lowest: ${fmt(sorted.at(-1).value)}.`,
  };
}

export function resultLabels(plan) {
  return {
    group: plan.group_by || "Group",
    value:
      plan.metric === "count_rows"
        ? "Rows"
        : `${METRIC_WORDS[plan.metric]} ${plan.measure}`,
    row_count: "Matching rows",
    valid_count: plan.metric === "count_rows" ? "Counted rows" : "Values used",
  };
}

// Save the result as a PNG picture of a horizontal bar chart. Drawn from the
// saved result rows, always on a white background so it shares well.
export function downloadChartImage({ rows, title, subtitle, valueLabel }) {
  const shown = rows.filter((r) => r.value != null).slice(0, 30);
  if (!shown.length) return;
  const scale = 2;
  const width = 960;
  const rowHeight = 44;
  const top = subtitle ? 120 : 96;
  const height = top + shown.length * rowHeight + 64;
  const canvas = document.createElement("canvas");
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const font = (weight, size) =>
    `${weight} ${size}px "Figtree Variable", Figtree, system-ui, sans-serif`;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = "#17181a";
  ctx.font = font(650, 26);
  ctx.fillText(title, 40, 56, width - 80);
  if (subtitle) {
    ctx.fillStyle = "#6b6a64";
    ctx.font = font(400, 16);
    ctx.fillText(subtitle, 40, 86, width - 80);
  }

  const label = (r) => (r.group == null ? "(empty)" : fmt(r.group));
  const labelWidth = 200;
  const valueWidth = 110;
  const barX = 40 + labelWidth + 16;
  const barMax = width - barX - valueWidth - 40;
  const max = Math.max(...shown.map((r) => Math.abs(r.value)), 0);
  const best = Math.max(...shown.map((r) => r.value));
  shown.forEach((r, i) => {
    const y = top + i * rowHeight;
    ctx.fillStyle = "#2b2c2e";
    ctx.font = font(500, 16);
    ctx.textAlign = "left";
    ctx.fillText(label(r), 40, y + 25, labelWidth);
    ctx.fillStyle = "#f2f1ec";
    ctx.beginPath();
    ctx.roundRect(barX, y + 6, barMax, 28, 6);
    ctx.fill();
    const w = max ? Math.max((Math.abs(r.value) / max) * barMax, 3) : 0;
    ctx.fillStyle = r.value === best ? "#0e6b5c" : "rgba(14, 107, 92, 0.45)";
    ctx.beginPath();
    ctx.roundRect(barX, y + 6, w, 28, 6);
    ctx.fill();
    ctx.fillStyle = "#17181a";
    ctx.font = font(600, 16);
    ctx.textAlign = "right";
    ctx.fillText(fmt(r.value), width - 40, y + 25);
  });

  ctx.textAlign = "left";
  ctx.fillStyle = "#6b6a64";
  ctx.font = font(400, 13);
  const note =
    rows.length > shown.length
      ? `Showing the first ${shown.length} of ${rows.length} groups. `
      : "";
  ctx.fillText(
    `${note}${valueLabel} · Made with SheetChat on this computer`,
    40,
    height - 28,
  );

  canvas.toBlob((blob) => {
    if (!blob) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `${
      title
        .replace(/[^\w\s-]/g, "")
        .trim()
        .slice(0, 60) || "chart"
    }.png`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }, "image/png");
}
