import { useEffect, useState } from "react";
import {
  IconAlertTriangle,
  IconCheck,
  IconPhoto,
  IconCopy,
  IconDownload,
  IconPlayerPlay,
  IconPlus,
  IconRefresh,
  IconX,
} from "@tabler/icons-react";
import {
  answerHeadline,
  downloadChartImage,
  dateTimeLabel,
  fmt,
  KIND_WORDS,
  resultLabels,
  samePlan,
} from "./lib.js";
import { DataTable, ResultChart } from "./components.jsx";

const OPERATORS = {
  text: [["eq", "is"]],
  number: [
    ["eq", "="],
    ["gte", "≥ at least"],
    ["lt", "< less than"],
  ],
  date: [
    ["eq", "is on"],
    ["gte", "on or after"],
    ["lt", "before"],
  ],
};

function Field({ label, children, hint }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="hint">{hint}</span>}
    </label>
  );
}

export function Builder({ dataset, plan, change }) {
  const columns = dataset.profile.columns;
  const numbers = columns.filter((c) => c.kind === "number");
  const kind = (name) => columns.find((c) => c.name === name)?.kind || "text";
  const choices = dataset.values || {};
  const setFilter = (i, next) =>
    change({
      ...plan,
      filters: plan.filters.map((f, j) => (j === i ? next : f)),
    });
  return (
    <div className="card builder">
      <section>
        <h3>Calculation</h3>
        <div className="field-grid">
          <Field label="Statistic">
            <select
              value={plan.metric}
              onChange={(e) =>
                change({
                  ...plan,
                  metric: e.target.value,
                  measure:
                    e.target.value === "count_rows"
                      ? null
                      : plan.measure || numbers[0]?.name,
                })
              }
            >
              <option value="sum" disabled={!numbers.length}>
                Sum
              </option>
              <option value="mean" disabled={!numbers.length}>
                Mean (average)
              </option>
              <option value="count_rows">Count rows</option>
            </select>
          </Field>
          <Field label="Of column">
            <select
              value={plan.measure ?? ""}
              disabled={plan.metric === "count_rows"}
              onChange={(e) => change({ ...plan, measure: e.target.value })}
            >
              {plan.metric === "count_rows" && <option value="">—</option>}
              {numbers.map((c) => (
                <option key={c.name}>{c.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Group by">
            <select
              value={plan.group_by ?? ""}
              onChange={(e) =>
                change({ ...plan, group_by: e.target.value || null })
              }
            >
              <option value="">No grouping</option>
              {columns.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.name} ({KIND_WORDS[c.kind]})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Output">
            <select
              value={plan.chart}
              onChange={(e) => change({ ...plan, chart: e.target.value })}
            >
              <option value="bar">Bar chart + table</option>
              <option value="table">Table only</option>
            </select>
          </Field>
        </div>
      </section>

      <section>
        <div className="section-head">
          <h3>Conditions</h3>
          <span className="hint">
            {plan.filters.length}/10 · rows must match all
          </span>
        </div>
        {!plan.filters.length && (
          <p className="hint">No conditions — every row is included.</p>
        )}
        {plan.filters.map((f, i) => {
          const k = kind(f.column);
          const listId = `values-${i}`;
          return (
            <div className="condition-row" key={i}>
              <select
                aria-label={`Condition ${i + 1} column`}
                value={f.column}
                onChange={(e) => {
                  const column = e.target.value;
                  const nextKind = kind(column);
                  setFilter(i, {
                    column,
                    operator: OPERATORS[nextKind].some(
                      ([op]) => op === f.operator,
                    )
                      ? f.operator
                      : "eq",
                    value:
                      nextKind === "text" ? choices[column]?.[0] || "" : "",
                  });
                }}
              >
                {columns.map((c) => (
                  <option key={c.name}>{c.name}</option>
                ))}
              </select>
              <select
                aria-label={`Condition ${i + 1} comparison`}
                value={f.operator}
                onChange={(e) =>
                  setFilter(i, { ...f, operator: e.target.value })
                }
              >
                {OPERATORS[k].map(([op, label]) => (
                  <option key={op} value={op}>
                    {label}
                  </option>
                ))}
              </select>
              <input
                aria-label={`Condition ${i + 1} value`}
                type={k === "date" ? "date" : "text"}
                inputMode={k === "number" ? "decimal" : undefined}
                list={k === "text" && choices[f.column] ? listId : undefined}
                placeholder={k === "number" ? "Number" : "Value"}
                value={f.value}
                onInput={(e) =>
                  setFilter(i, { ...f, value: e.currentTarget.value })
                }
                onChange={(e) => setFilter(i, { ...f, value: e.target.value })}
              />
              {k === "text" && choices[f.column] && (
                <datalist id={listId}>
                  {choices[f.column].map((v) => (
                    <option key={v} value={v} />
                  ))}
                </datalist>
              )}
              <button
                className="icon-button"
                aria-label={`Remove condition ${i + 1}`}
                onClick={() =>
                  change({
                    ...plan,
                    filters: plan.filters.filter((_, j) => j !== i),
                  })
                }
              >
                <IconX size={18} />
              </button>
            </div>
          );
        })}
        <button
          className="link"
          disabled={plan.filters.length >= 10}
          onClick={() => {
            const first = columns[0];
            change({
              ...plan,
              filters: [
                ...plan.filters,
                {
                  column: first.name,
                  operator: "eq",
                  value:
                    first.kind === "text" ? choices[first.name]?.[0] || "" : "",
                },
              ],
            });
          }}
        >
          <IconPlus size={17} />
          Add condition
        </button>
        <p className="hint">
          “before” and “less than” exclude the value itself. Rows empty in a
          condition’s column are excluded.
        </p>
      </section>
    </div>
  );
}

function RunDetails({ record }) {
  const items = [
    ["Run ID", record.run_id],
    ["Created", dateTimeLabel(record.created_at)],
    ["Source file", record.source_filename],
    ["Source SHA-256", record.source_sha256],
    ["Plan SHA-256", record.plan_sha256],
    ["Result SHA-256", record.result_sha256],
    [
      "Rows before → after conditions",
      `${record.rows_before} → ${record.rows_after_filter}`,
    ],
    ["Planner", `${record.planner.provider} / ${record.planner.model}`],
    ["Elapsed", `${fmt(record.elapsed_ms)} ms`],
    [
      "Versions",
      `app ${record.app_version} · Python ${record.python_version} · pandas ${record.pandas_version}`,
    ],
    ["Replay of", record.replay_of || "—"],
  ];
  return (
    <dl className="details">
      {items.map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function ResultTab({ run, plan, busy, onReplay }) {
  if (!run)
    return (
      <div className="empty">
        <IconPlayerPlay size={30} />
        <p>
          Run the analysis to see results here. Each run is saved and can be
          replayed later.
        </p>
      </div>
    );
  const { record, rows } = run;
  const labels = resultLabels(run.plan);
  const headline = answerHeadline(run.plan, rows);
  const stale = !samePlan(run.plan, plan);
  return (
    <div className="result-tab">
      {stale && (
        <div className="callout warning">
          <IconAlertTriangle size={19} />
          <span>
            Showing the last saved result. The settings have changed since — run
            again to update it.
          </span>
        </div>
      )}
      {record.replay_of && (
        <div className="callout success">
          <IconCheck size={19} />
          <span>
            Replay verified: result bytes match run{" "}
            {record.replay_of.slice(0, 8)}.
          </span>
        </div>
      )}
      {record.warnings.map((w, i) => (
        <div className="callout warning" key={i}>
          <IconAlertTriangle size={19} />
          <span>{w}</span>
        </div>
      ))}
      <p className="result-headline">
        {headline.lead} {headline.detail}
      </p>
      {run.plan.group_by && run.plan.chart === "bar" && rows.length > 1 && (
        <ResultChart rows={rows} valueLabel={labels.value} />
      )}
      <DataTable rows={rows} columns={run.columns} labels={labels} />
      <div className="toolbar">
        <a
          className="button secondary small"
          href={`/api/runs/${record.run_id}/download?kind=result`}
        >
          <IconDownload size={16} />
          Result CSV
        </a>
        {run.plan.group_by && rows.length > 1 && (
          <button
            className="button secondary small"
            onClick={() =>
              downloadChartImage({
                rows,
                title: record.request,
                subtitle: record.summary,
                valueLabel: labels.value,
              })
            }
          >
            <IconPhoto size={16} />
            Chart image
          </button>
        )}
        <a
          className="button secondary small"
          href={`/api/runs/${record.run_id}/download?kind=recipe`}
        >
          <IconDownload size={16} />
          Recipe
        </a>
        <a
          className="button secondary small"
          href={`/api/runs/${record.run_id}/download?kind=bundle`}
        >
          <IconDownload size={16} />
          Bundle (ZIP)
        </a>
        <button
          className="button secondary small"
          onClick={onReplay}
          disabled={busy}
        >
          <IconRefresh size={16} />
          Replay &amp; verify
        </button>
      </div>
      <details className="fold">
        <summary>Run record</summary>
        <RunDetails record={record} />
      </details>
      <details className="fold">
        <summary>Recipe</summary>
        <pre className="code">{run.recipe}</pre>
      </details>
    </div>
  );
}

function ColumnsTab({ dataset }) {
  const rows = dataset.profile.columns.map((c) => ({
    name: c.name,
    kind: KIND_WORDS[c.kind],
    missing: c.missing,
    detail:
      c.kind === "date" && dataset.dates[c.name]
        ? `${dataset.dates[c.name].start} → ${dataset.dates[c.name].end}`
        : dataset.values?.[c.name]
          ? `${dataset.values[c.name].length} distinct values`
          : "",
  }));
  return (
    <DataTable
      rows={rows}
      columns={["name", "kind", "missing", "detail"]}
      labels={{
        name: "Column",
        kind: "Type",
        missing: "Empty cells",
        detail: "Details",
      }}
    />
  );
}

function PlanTab({ plan, onApply }) {
  const [text, setText] = useState(JSON.stringify(plan, null, 2));
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    setText(JSON.stringify(plan, null, 2));
    setError("");
  }, [plan]);
  return (
    <div className="plan-tab">
      <p className="hint">
        The exact plan sent to the calculation engine. Edit and apply it to
        change the builder. The engine checks it before anything runs; no code
        is executed.
      </p>
      <textarea
        className="code"
        spellCheck="false"
        aria-label="Analysis plan JSON"
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={16}
      />
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      <div className="toolbar">
        <button
          className="button primary small"
          onClick={() => {
            let next;
            try {
              next = JSON.parse(text);
            } catch {
              setError(
                "This isn’t valid JSON. Check brackets, commas and quotes.",
              );
              return;
            }
            const ok =
              next &&
              typeof next === "object" &&
              ["sum", "mean", "count_rows"].includes(next.metric) &&
              Array.isArray(next.filters) &&
              next.filters.length <= 10 &&
              next.filters.every(
                (f) =>
                  f &&
                  typeof f.column === "string" &&
                  ["eq", "gte", "lt"].includes(f.operator) &&
                  typeof f.value === "string",
              ) &&
              (next.metric === "count_rows" ||
                typeof next.measure === "string");
            if (!ok) {
              setError(
                "A plan needs metric (sum, mean or count_rows), measure for sum/mean, and up to 10 filters with column, operator (eq, gte, lt) and a text value.",
              );
              return;
            }
            onApply({
              ...plan,
              ...next,
              group_by: next.group_by ?? null,
              measure: next.metric === "count_rows" ? null : next.measure,
            });
            setError("");
          }}
        >
          Apply plan
        </button>
        <button
          className="button secondary small"
          onClick={() =>
            navigator.clipboard?.writeText(text).then(() => {
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            })
          }
        >
          <IconCopy size={16} />
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
    </div>
  );
}

export function AdvancedView({
  dataset,
  plan,
  request,
  onRename,
  changePlan,
  onStartFrom,
  preview,
  preparing,
  prepareError,
  busy,
  run,
  onRun,
  onReplay,
}) {
  const [tab, setTab] = useState("result");
  const canRun = preview && !preparing && !busy;
  useEffect(() => {
    const key = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && canRun) {
        e.preventDefault();
        onRun();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [canRun, onRun]);
  useEffect(() => {
    if (run) setTab("result");
  }, [run]);
  return (
    <section className="view advanced">
      <header className="adv-header">
        <Field label="Analysis name">
          <input
            value={request}
            maxLength={2000}
            onChange={(e) => onRename(e.target.value)}
          />
        </Field>
        <Field label="Start from">
          <select
            value=""
            onChange={(e) => {
              const item = dataset.suggestions[Number(e.target.value)];
              if (item) onStartFrom(item);
            }}
          >
            <option value="">Choose a template…</option>
            {dataset.suggestions.map((s, i) => (
              <option key={s.title} value={i}>
                {s.title}
              </option>
            ))}
          </select>
        </Field>
      </header>

      <div className="adv-grid">
        <Builder dataset={dataset} plan={plan} change={changePlan} />

        <div className="adv-main">
          <div className="card run-bar">
            <div>
              <span className="eyebrow">Will run</span>
              <p>
                {prepareError ? (
                  <span className="error-text">{prepareError}</span>
                ) : preparing ? (
                  "Checking settings…"
                ) : (
                  preview?.summary || "—"
                )}
              </p>
            </div>
            <button
              className="button primary"
              disabled={!canRun}
              onClick={onRun}
              title="Run (Ctrl/⌘ + Enter)"
            >
              <IconPlayerPlay size={18} />
              {busy ? "Running…" : "Run"}
            </button>
          </div>

          <div className="card">
            <div className="tabs" role="tablist">
              {[
                ["result", "Result"],
                ["data", "Data"],
                ["columns", "Columns"],
                ["plan", "Plan JSON"],
              ].map(([id, label]) => (
                <button
                  key={id}
                  role="tab"
                  aria-selected={tab === id}
                  onClick={() => setTab(id)}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="tab-body">
              {tab === "result" && (
                <ResultTab
                  run={run}
                  plan={plan}
                  busy={busy}
                  onReplay={onReplay}
                />
              )}
              {tab === "data" && (
                <>
                  <p className="hint">
                    {dataset.profile.filename} · showing the first{" "}
                    {dataset.rows.length} of{" "}
                    {dataset.profile.rows.toLocaleString()} rows. Calculations
                    always use every row.
                  </p>
                  <DataTable
                    rows={dataset.rows}
                    columns={dataset.profile.columns.map((c) => c.name)}
                  />
                </>
              )}
              {tab === "columns" && <ColumnsTab dataset={dataset} />}
              {tab === "plan" && (
                <PlanTab
                  plan={plan}
                  onApply={(next) =>
                    changePlan({
                      ...next,
                      dataset_id: dataset.profile.dataset_id,
                    })
                  }
                />
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
