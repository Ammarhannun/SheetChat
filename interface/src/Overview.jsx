import { useEffect, useState } from "react";
import {
  IconArrowRight,
  IconFilter,
  IconRefresh,
  IconMessage,
  IconChartBar,
  IconTable,
} from "@tabler/icons-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, fmt, answerHeadline, describePlan, resultLabels } from "./lib.js";
import { DataTable } from "./components.jsx";
import { Builder } from "./Advanced.jsx";
import { plainWarning } from "./Guided.jsx";
import { SessionOverview as SessionSummary } from "./Sessions.jsx";

const number = (value) =>
  typeof value === "number" &&
  value !== 0 &&
  (Math.abs(value) < 0.01 || Math.abs(value) >= 1e9)
    ? value.toExponential(4)
    : typeof value === "number"
      ? value.toLocaleString(undefined, { maximumFractionDigits: 2 })
      : fmt(value);

// Real values, with a shared zero baseline for positive and negative quantities.
function Bars({ rows, onSelect, label, limit = 8 }) {
  const shown = rows.filter((r) => r.value != null).slice(0, limit);
  const min = Math.min(0, ...shown.map((r) => r.value)),
    max = Math.max(0, ...shown.map((r) => r.value));
  const scale = Math.max(Math.abs(min), Math.abs(max), 1),
    range = max / scale - min / scale || 1,
    zero = (-min / scale / range) * 100;
  return (
    <div className="overview-bars" aria-label={label}>
      {shown.map((row, i) => {
        const name =
          row.label ??
          (row.group == null
            ? "(empty)"
            : String(row.group).replace(/T00:00:00(?:\.000)?Z?$/, ""));
        const content = (
          <>
            <span className="overview-bar-label" title={name}>
              {name}
            </span>
            <span className="overview-track">
              <span className="overview-zero" style={{ left: `${zero}%` }} />
              <span
                className="overview-fill"
                style={{
                  left: `${row.value < 0 ? zero + (row.value / scale / range) * 100 : zero}%`,
                  width: `${(Math.abs(row.value) / scale / range) * 100}%`,
                }}
              />
            </span>
            <strong>{number(row.value)}</strong>
          </>
        );
        return onSelect && row.group !== null ? (
          <button
            key={i}
            className="overview-bar"
            aria-label={`Focus on ${name}`}
            onClick={() => onSelect(row)}
          >
            {content}
          </button>
        ) : (
          <div key={i} className="overview-bar">
            {content}
          </div>
        );
      })}
      {rows.length > limit && (
        <p className="hint">
          Showing {limit} of {rows.length.toLocaleString()} groups. The table
          includes every group.
        </p>
      )}
    </div>
  );
}

function Stat({ label, value, detail }) {
  return (
    <div className="overview-stat">
      <span>{label}</span>
      <strong>{number(value)}</strong>
      {detail && <small>{detail}</small>}
    </div>
  );
}

function FindingTrend({ rows, measure }) {
  const scale = Math.max(...rows.map((row) => Math.abs(row.value))) || 1;
  const chartRows = rows.map((row) => ({
    ...row,
    scaled: row.value == null ? null : row.value / scale,
  }));
  return (
    <div
      className="chart finding-trend"
      aria-label={`Average ${measure} over time`}
    >
      <ResponsiveContainer width="100%" height={176}>
        <LineChart
          data={chartRows}
          margin={{ top: 10, right: 20, left: 0, bottom: 2 }}
        >
          <CartesianGrid vertical={false} strokeDasharray="3 3" />
          <XAxis dataKey="group" tick={{ fontSize: 11 }} minTickGap={24} />
          <YAxis
            width={58}
            tick={{ fontSize: 11 }}
            tickFormatter={(value) => number(value * scale)}
            domain={["dataMin", "dataMax"]}
          />
          <Tooltip
            formatter={(_, __, entry) => [
              number(entry?.payload?.value),
              `Average ${measure}`,
            ]}
          />
          <Line
            dataKey="scaled"
            stroke="var(--accent-text)"
            strokeWidth={2}
            dot={{ r: 3 }}
            connectNulls={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function FindingCard({
  finding,
  filename,
  explanation,
  busy,
  onAsk,
  onExplore,
}) {
  const { start, end, measure, dimension, interval, rows } = finding;
  const trend = finding.id === "time";
  const title = trend
    ? `Average ${measure} over time`
    : `Average ${measure} by ${dimension}`;
  const excluded = finding.source_rows - finding.used_rows;
  return (
    <article className="card finding-card">
      <h3>{title}</h3>
      <p className="finding-summary">
        {trend ? (
          <>
            Average {measure} went from <strong>{number(start.value)}</strong> (
            {start.group}) to <strong>{number(end.value)}</strong> ({end.group}
            ).
          </>
        ) : (
          <>
            <strong>{end.group}</strong> had the highest average (
            {number(end.value)}), and <strong>{start.group}</strong> had the
            lowest ({number(start.value)}) among the groups shown.
          </>
        )}
      </p>
      {trend ? (
        <FindingTrend rows={rows} measure={measure} />
      ) : (
        <Bars rows={[...rows].reverse()} label={title} />
      )}
      {explanation && (
        <p className="finding-reading">
          <strong>Local AI explanation</strong>
          {explanation.reading}
        </p>
      )}
      <p className="hint finding-source">
        {filename} · {finding.used_rows.toLocaleString()} of{" "}
        {finding.source_rows.toLocaleString()} rows used
      </p>
      <details className="fold">
        <summary>How this was calculated</summary>
        <p className="hint">
          Average {measure}{" "}
          {trend ? `per ${interval} using ${dimension}` : `by ${dimension}`}.
          Each {trend ? "period" : "group"} needs at least{" "}
          {finding.minimum_per_group} measurements.
          {excluded > 0 &&
            ` ${excluded.toLocaleString()} rows had missing values or belonged to a group or period with too few measurements.`}
          {trend &&
            " Gaps mark periods without enough measurements. The headline compares the first and last periods shown."}
        </p>
        <DataTable
          rows={rows}
          columns={["group", "value", "count"]}
          labels={{
            group: trend
              ? {
                  day: "Date",
                  week: "Week starting",
                  month: "Month",
                  year: "Year",
                }[interval]
              : dimension,
            value: `Average ${measure}`,
            count: "Measurements",
          }}
          pageSize={8}
        />
      </details>
      <div className="reply-actions finding-actions">
        <button
          className="button secondary small"
          disabled={busy}
          onClick={() => onAsk(explanation?.question)}
        >
          <IconMessage size={15} />
          Ask about this
        </button>
        <button className="link" disabled={busy} onClick={onExplore}>
          Explore in Advanced
        </button>
      </div>
    </article>
  );
}

function OverviewFindings({
  session,
  dataset,
  onSelect,
  onAsk,
  onExplore,
  busy,
  modelReady,
}) {
  const id = dataset.profile.dataset_id;
  const findings = dataset.overview.findings || [];
  const available = findings.length > 0;
  const [loaded, setLoaded] = useState(null);
  const explanations = loaded?.id === id ? loaded.explanations : null;
  useEffect(() => {
    if (!modelReady || !available) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api(
        "/session/insight-explanations",
        { session_id: session.id, dataset_id: id },
        controller.signal,
      )
        .then(({ explanations }) => {
          if (!controller.signal.aborted) setLoaded({ id, explanations });
        })
        .catch(() => {});
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [session.id, id, modelReady, available]);

  const fileName = (source) =>
    source.origin?.filenames.join(" + ") || source.profile.filename;
  return (
    <section className="overview-findings" aria-labelledby="findings-heading">
      <div className="section-head overview-section-heading">
        <div>
          <h2 id="findings-heading">What stands out</h2>
          <p className="hint">Patterns calculated from the selected file.</p>
        </div>
        {session.datasets.length > 1 && (
          <label className="finding-file-picker">
            <span>File to explore</span>
            <select
              value={id}
              disabled={busy}
              onChange={(event) => onSelect(event.target.value)}
            >
              {session.datasets.map((source) => (
                <option
                  key={source.profile.dataset_id}
                  value={source.profile.dataset_id}
                >
                  {fileName(source)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {available ? (
        <div className="file-overview-grid">
          {findings.map((finding) => (
            <FindingCard
              key={`${id}:${finding.id}`}
              finding={finding}
              filename={fileName(dataset)}
              explanation={explanations?.[finding.id]}
              busy={busy}
              onAsk={(question) => onAsk(dataset, null, finding, question)}
              onExplore={() => onExplore(dataset, finding)}
            />
          ))}
        </div>
      ) : (
        <p className="card finding-empty">
          No clear group differences or changes over time in {fileName(dataset)}
          . You can still explore the file below.
        </p>
      )}
    </section>
  );
}

function FileOverview({ dataset, onExplore, onQuestion }) {
  const info = dataset.overview;
  const measures = info.columns.filter((c) => c.role === "measurement");
  const labels = info.columns.filter((c) =>
    ["label", "category", "date"].includes(c.role),
  );
  const [distribution, setDistribution] = useState(false);
  const first = measures[0];
  const defaultRows = info.default_rows;
  const group = info.default_plan.group_by;
  const heading = group
    ? `${first ? `Average ${first.name}` : "Records"} by ${group}`
    : first
      ? `How ${first.name} is spread`
      : "What this file contains";
  const rows = distribution || !group ? first?.distribution || [] : defaultRows;
  const title =
    !distribution && group
      ? heading
      : first
        ? `${first.name} distribution`
        : heading;
  const missing = dataset.profile.columns.reduce(
    (sum, c) => sum + c.missing,
    0,
  );
  return (
    <article
      className="card file-overview"
      aria-label={`Overview of ${dataset.profile.filename}`}
    >
      <div className="section-head">
        <div>
          <h2>{dataset.profile.filename}</h2>
          <p className="hint">
            {dataset.profile.rows.toLocaleString()} rows · {info.columns.length}{" "}
            columns
          </p>
        </div>
        <button
          className="button secondary small"
          onClick={() => onExplore(dataset)}
        >
          Explore
          <IconArrowRight size={15} />
        </button>
      </div>
      {measures.length > 0 ? (
        <div className="file-metrics">
          {measures.slice(0, 3).map((c) => (
            <Stat
              key={c.name}
              label={`Average ${c.name}`}
              value={c.average}
              detail={`${c.valid.toLocaleString()} values · range ${fmt(c.minimum)}–${fmt(c.maximum)}`}
            />
          ))}
        </div>
      ) : (
        <p className="hint">
          {info.columns.some((c) => c.role === "identifier")
            ? "Identifiers are treated as labels. No measurement column was selected automatically."
            : "This file contains labels or dates. Explore record counts and categories."}
        </p>
      )}
      {rows.length > 0 && (
        <div className="file-chart">
          <div className="section-head">
            <h3>{title}</h3>
            {first && group && (
              <button
                className="link"
                onClick={() => setDistribution(!distribution)}
              >
                {distribution ? `Compare ${group}` : "Show distribution"}
              </button>
            )}
          </div>
          {(distribution || !group) && (
            <p className="hint">
              Number of records in each range. Ranges include the lower bound;
              only the final range includes its upper bound.
            </p>
          )}
          <Bars rows={rows} label={title} />
          <details className="fold">
            <summary>All chart values</summary>
            {distribution || !group ? (
              <DataTable
                rows={rows.map((r) => ({ range: r.label, records: r.value }))}
                columns={["range", "records"]}
                labels={{ range: "Range", records: "Records" }}
              />
            ) : (
              <DataTable
                rows={rows}
                columns={["group", "value", "row_count", "valid_count"]}
                labels={resultLabels(info.default_plan)}
                pageSize={10}
              />
            )}
          </details>
        </div>
      )}
      {info.warning && <p className="callout warning">{info.warning}</p>}
      <div
        className={`file-quality${missing || info.duplicate_rows ? " attention" : ""}`}
      >
        <strong>
          {missing
            ? `${missing.toLocaleString()} empty ${missing === 1 ? "cell" : "cells"}`
            : "No empty cells"}
        </strong>
        <span>
          {info.duplicate_rows
            ? `${info.duplicate_rows.toLocaleString()} repeated rows after the first occurrence. Check whether they are intentional.`
            : "No repeated rows found."}
        </span>
      </div>
      <div className="file-facts">
        {labels.slice(0, 4).map((c) => (
          <span key={c.name}>
            <strong>{c.name}</strong>
            {c.kind === "date"
              ? `${c.start} to ${c.end}`
              : `${c.distinct.toLocaleString()} distinct values`}
          </span>
        ))}
      </div>
      <details className="fold">
        <summary>All columns and calculation details</summary>
        <p className="hint">
          Calculated automatically from all rows in this file. Empty
          measurements are excluded from averages. Labels and identifiers are
          inferred from column names; Advanced lets you choose other columns.
        </p>
        <DataTable
          rows={info.columns.map((c) => ({
            column: c.name,
            type: c.kind,
            role: c.role,
            empty: c.missing,
            distinct: c.distinct,
            average: c.average ?? null,
            minimum: c.minimum ?? null,
            maximum: c.maximum ?? null,
          }))}
          columns={[
            "column",
            "type",
            "role",
            "empty",
            "distinct",
            "average",
            "minimum",
            "maximum",
          ]}
          labels={{
            column: "Column",
            type: "Type",
            role: "Used as",
            empty: "Empty cells",
            distinct: "Distinct",
            average: "Average",
            minimum: "Lowest",
            maximum: "Highest",
          }}
          pageSize={10}
        />
        {measures.map(
          (c) =>
            c.note && (
              <p key={c.name} className="hint">
                {c.name}: {c.note}
              </p>
            ),
        )}
      </details>
      <div className="reply-actions">
        <button className="link" onClick={() => onQuestion(dataset)}>
          <IconMessage size={15} />
          Ask about this file
        </button>
        <button className="link" onClick={() => onExplore(dataset)}>
          Filter and explore
        </button>
      </div>
    </article>
  );
}

function Explorer({ session, state, onChange, onAsk, busy }) {
  const datasets = session.datasets;
  const dataset =
    datasets.find((d) => d.profile.dataset_id === state.datasetId) ||
    datasets[0];
  const validState = state.plan?.dataset_id === dataset?.profile.dataset_id;
  const plan = validState ? state.plan : dataset?.overview.default_plan;
  const compare = validState ? state.compareMeasure || "" : "";
  const [loaded, setLoaded] = useState(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(false),
    [tab, setTab] = useState("chart");
  const signature = JSON.stringify([session.id, plan, compare]);
  const data = loaded?.signature === signature ? loaded.data : null;
  useEffect(
    () => setTab(plan?.chart === "table" ? "table" : "chart"),
    [plan?.chart],
  );
  useEffect(() => {
    if (!dataset || !plan) return;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    const timer = setTimeout(
      () =>
        api(
          "/session/explore",
          {
            session_id: session.id,
            dataset_id: dataset.profile.dataset_id,
            plan,
            compare_measure: compare || null,
          },
          controller.signal,
        )
          .then((payload) => {
            if (!controller.signal.aborted)
              setLoaded({ signature, data: payload });
          })
          .catch((e) => {
            if (e.name !== "AbortError") setError(e.message);
          })
          .finally(() => {
            if (!controller.signal.aborted) setLoading(false);
          }),
      250,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [signature]);
  if (!dataset) return null;
  const patch = (next) =>
    onChange({
      ...state,
      mode: "advanced",
      datasetId: dataset.profile.dataset_id,
      plan: next,
      compareMeasure: next.metric === "count_rows" ? "" : compare,
    });
  const reset = () =>
    onChange({
      ...state,
      mode: "advanced",
      datasetId: dataset.profile.dataset_id,
      plan: structuredClone(dataset.overview.default_plan),
      compareMeasure: "",
    });
  function selectGroup(row) {
    if (row.group == null || !plan.group_by) return;
    const kind = dataset.profile.columns.find(
      (c) => c.name === plan.group_by,
    )?.kind;
    const value =
      kind === "date" ? String(row.group).slice(0, 10) : String(row.group);
    patch({
      ...plan,
      filters: [
        ...plan.filters.filter((f) => f.column !== plan.group_by),
        { column: plan.group_by, operator: "eq", value },
      ],
    });
  }
  const columns = dataset.profile.columns;
  const result = data?.rows || [];
  const summary = data && answerHeadline(plan, result);
  return (
    <section
      className="overview-explorer"
      aria-label="Interactive data explorer"
    >
      <div className="explorer-toolbar">
        <label className="field">
          <span className="field-label">Explore data from</span>
          <select
            aria-label="Overview source"
            disabled={busy}
            value={dataset.profile.dataset_id}
            onChange={(e) => {
              const d = datasets.find(
                (item) => item.profile.dataset_id === e.target.value,
              );
              onChange({
                ...state,
                datasetId: e.target.value,
                plan: structuredClone(d.overview.default_plan),
                compareMeasure: "",
              });
            }}
          >
            {datasets.map((d) => (
              <option key={d.profile.dataset_id} value={d.profile.dataset_id}>
                {d.profile.filename}
                {d.origin ? ` · ${d.origin.filenames.join(" + ")}` : ""}
              </option>
            ))}
          </select>
        </label>
        <button className="button secondary small" onClick={reset}>
          <IconRefresh size={16} />
          Reset view
        </button>
      </div>
      {dataset.origin && (
        <p className="callout info">{dataset.origin.explanation}</p>
      )}
      <p className="hint">
        Change a setting to update the view. Click a chart bar to focus on that
        group. Your original file stays unchanged.
      </p>
      <Builder dataset={dataset} plan={plan} change={patch} />
      {plan.metric !== "count_rows" && (
        <label className="field overview-compare">
          <span className="field-label">
            Compare another number column (same units and meaning)
          </span>
          <select
            aria-label="Compare number column"
            value={compare}
            onChange={(e) =>
              onChange({
                ...state,
                datasetId: dataset.profile.dataset_id,
                plan,
                compareMeasure: e.target.value,
              })
            }
          >
            <option value="">No comparison</option>
            {columns
              .filter((c) => c.kind === "number" && c.name !== plan.measure)
              .map((c) => (
                <option key={c.name}>{c.name}</option>
              ))}
          </select>
          <span className="hint">
            Only choose a column measured on the same scale. The platform cannot
            infer units from a CSV.
          </span>
        </label>
      )}
      <div className="selection-strip">
        <IconFilter size={17} />
        <span>
          {plan.filters.length
            ? `${plan.filters.length} active ${plan.filters.length === 1 ? "condition" : "conditions"}`
            : "All rows included"}
        </span>
        <span>{describePlan(plan, columns)}</span>
      </div>
      {error && (
        <p className="callout error" role="alert">
          {error}
        </p>
      )}
      <div className="exploration-status" role="status">
        {loading
          ? "Updating from your data…"
          : data
            ? `${data.matched_rows.toLocaleString()} of ${data.source_rows.toLocaleString()} rows match`
            : "Choose valid settings to explore."}
      </div>
      {data && (
        <div className="card exploration-result">
          <p className="answer-lead">{summary.lead}</p>
          {summary.detail && <p className="answer-detail">{summary.detail}</p>}
          <div className="selection-stats">
            <Stat label="Matching records" value={data.matched_rows} />
            {data.summary && (
              <>
                <Stat label="Values used" value={data.summary.valid} />
                <Stat label="Lowest" value={data.summary.minimum} />
                <Stat label="Highest" value={data.summary.maximum} />
              </>
            )}
          </div>
          {data.warnings.map((w) => (
            <p className="callout warning" key={w}>
              {plainWarning(w, plan, result)}
            </p>
          ))}
          <div className="segmented" role="group" aria-label="Explore as">
            {[
              ["chart", <IconChartBar size={16} />],
              ["table", <IconTable size={16} />],
              ["rows", null],
            ].map(([id, icon]) => (
              <button
                key={id}
                aria-pressed={tab === id}
                onClick={() => setTab(id)}
              >
                {icon}
                {id === "rows"
                  ? "Source rows"
                  : id === "table"
                    ? "Table"
                    : "Chart"}
              </button>
            ))}
          </div>
          {tab === "rows" ? (
            <>
              <p className="hint">
                First {data.sample.length} of{" "}
                {data.matched_rows.toLocaleString()} matching source rows. All
                matching rows were used in the statistics.
              </p>
              <DataTable
                rows={data.sample}
                columns={columns.map((c) => c.name)}
                pageSize={10}
              />
            </>
          ) : (
            <div className={data.comparison ? "comparison-panels" : ""}>
              <div>
                {data.comparison && (
                  <>
                    <h3>{plan.measure}</h3>
                    <p className="hint">
                      {result
                        .reduce((n, r) => n + r.valid_count, 0)
                        .toLocaleString()}{" "}
                      non-empty values used
                    </p>
                  </>
                )}
                {tab === "chart" && plan.group_by && result.length ? (
                  <Bars
                    rows={result}
                    label={`Interactive ${plan.group_by} chart`}
                    onSelect={selectGroup}
                    limit={12}
                  />
                ) : (
                  <DataTable
                    rows={result}
                    columns={
                      plan.group_by
                        ? ["group", "value", "row_count", "valid_count"]
                        : ["value", "row_count", "valid_count"]
                    }
                    labels={resultLabels(plan)}
                    pageSize={10}
                  />
                )}
              </div>
              {data.comparison && (
                <div>
                  <h3>{data.comparison.measure}</h3>
                  <p className="hint">
                    {data.comparison.rows
                      .reduce((n, r) => n + r.valid_count, 0)
                      .toLocaleString()}{" "}
                    non-empty values used
                  </p>
                  {data.comparison.warnings?.map((w) => (
                    <p className="callout warning" key={w}>
                      {plainWarning(
                        w,
                        { ...plan, measure: data.comparison.measure },
                        data.comparison.rows,
                      )}
                    </p>
                  ))}
                  {tab === "chart" && plan.group_by ? (
                    <Bars
                      rows={data.comparison.rows}
                      label={`Comparison ${data.comparison.measure}`}
                      onSelect={selectGroup}
                      limit={12}
                    />
                  ) : (
                    <DataTable
                      rows={data.comparison.rows}
                      columns={
                        plan.group_by
                          ? ["group", "value", "row_count", "valid_count"]
                          : ["value", "row_count", "valid_count"]
                      }
                      labels={resultLabels({
                        ...plan,
                        measure: data.comparison.measure,
                      })}
                      pageSize={10}
                    />
                  )}
                </div>
              )}
            </div>
          )}
          <details className="fold">
            <summary>How this view is calculated</summary>
            <p>{describePlan(plan, columns)}</p>
            <p>
              Statistics include all matching rows. Empty measurements are
              skipped. This exploration is calculated locally and has not been
              added as a saved answer.
            </p>
            <pre>{JSON.stringify(plan, null, 2)}</pre>
          </details>
        </div>
      )}
      <div className="explorer-handoff">
        <div>
          <strong>Want to go further?</strong>
          <p className="hint">
            Carry these files and conditions into Conversation. Custom answers
            are checked before saving.
          </p>
        </div>
        <button
          className="button primary"
          disabled={!data || loading || !!error || busy}
          onClick={() => onAsk(dataset, plan)}
        >
          <IconMessage size={17} />
          Ask about this selection
        </button>
      </div>
    </section>
  );
}

export function Overview({
  session,
  state,
  onChange,
  onGoal,
  onPick,
  onFiles,
  onCombine,
  onAsk,
  busy,
  modelReady,
}) {
  const originals = session.datasets.filter((d) => !d.origin),
    combined = session.datasets.filter((d) => d.origin);
  const advanced = state.mode === "advanced";
  const selected =
    session.datasets.find(
      (d) => d.profile.dataset_id === state.findingSourceId,
    ) || session.datasets.at(-1);
  const explore = (d, finding) => {
    const plan = structuredClone(d.overview.default_plan);
    if (finding) {
      plan.measure = finding.measure;
      plan.metric = "mean";
      plan.group_by = finding.dimension;
      plan.chart = "bar";
    }
    onChange({
      ...state,
      mode: "advanced",
      datasetId: d.profile.dataset_id,
      plan,
      compareMeasure: "",
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  return (
    <main className="overview-page">
      <div className="overview-page-title">
        <div>
          <h1>Overview</h1>
          <p className="hint">A live picture of every file in this session.</p>
        </div>
        <div className="mode-switch" role="group" aria-label="Overview mode">
          {[
            ["simple", "Simple"],
            ["advanced", "Advanced"],
          ].map(([id, title]) => (
            <button
              key={id}
              aria-pressed={
                state.mode === id || (!state.mode && id === "simple")
              }
              onClick={() => onChange({ ...state, mode: id })}
            >
              {title}
            </button>
          ))}
        </div>
      </div>
      <SessionSummary
        session={session}
        onGoal={onGoal}
        onPick={onPick}
        onFiles={onFiles}
        onCombine={onCombine}
        busy={busy}
      />
      {!session.datasets.length && (
        <div className="empty-state">
          <h2>Bring your first file.</h2>
          <p>
            Add a CSV to see its statistics and starting questions
            automatically.
          </p>
          <button className="button primary" disabled={busy} onClick={onPick}>
            Add CSVs
          </button>
        </div>
      )}
      {session.datasets.length > 0 &&
        (advanced ? (
          <Explorer
            session={session}
            state={state}
            onChange={onChange}
            onAsk={onAsk}
            busy={busy}
          />
        ) : (
          <>
            <OverviewFindings
              session={session}
              dataset={selected}
              onSelect={(id) => onChange({ ...state, findingSourceId: id })}
              onAsk={onAsk}
              onExplore={explore}
              busy={busy}
              modelReady={modelReady}
            />
            <div className="overview-section-heading">
              <h2>Your files, explained</h2>
              <p className="hint">
                Each file is summarised separately. No files are merged
                automatically.
              </p>
            </div>
            <div className="file-overview-grid">
              {originals.map((d) => (
                <FileOverview
                  key={d.profile.dataset_id}
                  dataset={d}
                  onExplore={explore}
                  onQuestion={(source) => onAsk(source, null)}
                />
              ))}
            </div>
          </>
        ))}
      {!advanced && combined.length > 0 && (
        <section className="combined-overview">
          <h2>Your combined views</h2>
          <p className="hint">
            Created with your approval. Their rows are excluded from the
            session’s source totals.
          </p>
          {combined.map((d) => (
            <div className="card combined-view-row" key={d.profile.dataset_id}>
              <div>
                <strong>{d.origin.filenames.join(" + ")}</strong>
                <p className="hint">
                  {d.profile.rows.toLocaleString()} rows ·{" "}
                  {d.origin.method === "stack"
                    ? "Rows put together"
                    : `Linked by ${d.origin.key}`}
                </p>
              </div>
              <button
                className="button secondary small"
                onClick={() => explore(d)}
              >
                Explore this view
              </button>
            </div>
          ))}
        </section>
      )}
      <div className="overview-method">
        <strong>About these numbers</strong>
        <p>
          Calculated on this computer from the full CSVs. Averages use non-empty
          values. Identifier and label defaults are inferred from names; you can
          change the columns in Advanced. Summary figures are rounded for
          readability. These summaries describe the data, without assuming what
          caused a difference.
        </p>
      </div>
    </main>
  );
}
