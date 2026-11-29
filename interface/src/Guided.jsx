import { useEffect, useState } from "react";
import {
  IconArrowLeft,
  IconArrowRight,
  IconAlertTriangle,
  IconCheck,
  IconChartBar,
  IconChartDots,
  IconDownload,
  IconInfoCircle,
  IconListNumbers,
  IconPencil,
  IconPlus,
  IconRefresh,
  IconSum,
  IconTable,
  IconX,
} from "@tabler/icons-react";
import {
  answerHeadline,
  capitalise,
  dateTimeLabel,
  describeConditions,
  describePlan,
  resultLabels,
  shiftDay,
} from "./lib.js";
import { ColumnChips, DataTable, Pill, ResultChart } from "./components.jsx";

const ICONS = {
  sum: IconSum,
  mean: IconChartDots,
  count_rows: IconListNumbers,
};

export function GuidedSteps({ step, canCheck, canAnswer, go }) {
  const steps = [
    ["ask", "Ask", true],
    ["check", "Check", canCheck],
    ["answer", "Answer", canAnswer],
  ];
  const index = steps.findIndex(([id]) => id === step);
  return (
    <ol className="steps" aria-label="Progress">
      {steps.map(([id, label, enabled], i) => (
        <li
          key={id}
          className={i === index ? "current" : i < index ? "done" : ""}
        >
          <button
            disabled={!enabled}
            onClick={() => go(id)}
            aria-current={i === index ? "step" : undefined}
          >
            <span className="step-dot">
              {i < index ? <IconCheck size={15} /> : i + 1}
            </span>
            {label}
          </button>
        </li>
      ))}
    </ol>
  );
}

export function AskView({
  dataset,
  input,
  setInput,
  onChoose,
  onAsk,
  questionHelp,
  onSetUpMyself,
  busy,
}) {
  const [peek, setPeek] = useState(false);
  const columns = dataset.profile.columns;
  return (
    <section className="view">
      <header className="view-header">
        <h1>What would you like to know?</h1>
        <p className="lede">
          Pick a question about <strong>{dataset.profile.filename}</strong>.
          You’ll see exactly what will be calculated before anything runs.
        </p>
      </header>

      <div className="suggestions">
        {dataset.suggestions.map((item) => {
          const Icon = ICONS[item.plan.metric] || IconTable;
          return (
            <button
              key={item.title}
              className="suggestion"
              onClick={() => onChoose(item)}
            >
              <span className="suggestion-icon">
                <Icon size={22} />
              </span>
              <span className="suggestion-text">
                <strong>{capitalise(item.title)}</strong>
                <small>{item.detail}</small>
              </span>
              <IconArrowRight size={20} className="suggestion-arrow" />
            </button>
          );
        })}
      </div>

      <form
        className="ask-own"
        onSubmit={(e) => {
          e.preventDefault();
          onAsk();
        }}
      >
        <label htmlFor="question">Or type your own question</label>
        <div className="ask-row">
          <input
            id="question"
            maxLength={2000}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={`For example: ${dataset.suggestions[0]?.title || "count records"}`}
          />
          <button className="button secondary" disabled={!input.trim() || busy}>
            Continue
            <IconArrowRight size={18} />
          </button>
        </div>
        {questionHelp && (
          <div className="callout info" role="status">
            <IconInfoCircle size={20} />
            <div>
              <strong>This question needs a different calculation.</strong>
              <p>
                You can choose the calculation settings yourself. Your question
                will be kept, and you can review the method before running it.
              </p>
              <button
                type="button"
                className="button primary small"
                onClick={onSetUpMyself}
              >
                Choose the settings myself
                <IconArrowRight size={17} />
              </button>
            </div>
          </div>
        )}
      </form>

      <details
        className="peek"
        open={peek}
        onToggle={(e) => setPeek(e.currentTarget.open)}
      >
        <summary>
          <span>
            <strong>Peek at your data</strong>
            <small>
              {dataset.profile.rows.toLocaleString()} rows · {columns.length}{" "}
              columns
            </small>
          </span>
          <IconArrowRight size={18} className="peek-arrow" />
        </summary>
        <ColumnChips columns={columns} />
        <DataTable
          rows={dataset.rows}
          columns={columns.map((c) => c.name)}
          pageSize={8}
        />
      </details>
    </section>
  );
}

function DateChooser({ dataset, plan, dateColumn, change, onClose }) {
  const bounds = dataset.dates[dateColumn.name];
  const current = (op) =>
    plan.filters.find((f) => f.column === dateColumn.name && f.operator === op)
      ?.value;
  const [start, setStart] = useState(current("gte") || bounds.start);
  const [end, setEnd] = useState(
    current("lt") ? shiftDay(current("lt"), -1) : bounds.end,
  );
  const [error, setError] = useState("");
  return (
    <div className="date-chooser">
      <label>
        From
        <input
          type="date"
          value={start}
          min={bounds.start}
          max={bounds.end}
          onInput={(e) => setStart(e.currentTarget.value)}
          onChange={(e) => setStart(e.target.value)}
        />
      </label>
      <label>
        To
        <input
          type="date"
          value={end}
          min={bounds.start}
          max={bounds.end}
          onInput={(e) => setEnd(e.currentTarget.value)}
          onChange={(e) => setEnd(e.target.value)}
        />
      </label>
      <button
        className="button primary small"
        onClick={() => {
          if (!start || !end || start > end) {
            setError("Choose a start date on or before the end date.");
            return;
          }
          change({
            ...plan,
            filters: [
              ...plan.filters.filter((f) => f.column !== dateColumn.name),
              { column: dateColumn.name, operator: "gte", value: start },
              {
                column: dateColumn.name,
                operator: "lt",
                value: shiftDay(end, 1),
              },
            ],
          });
          onClose();
        }}
      >
        Use these dates
      </button>
      <p className="hint">
        Both dates are included. Your file runs from {bounds.start} to{" "}
        {bounds.end}.
      </p>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function GuidedMethod({
  dataset,
  plan,
  change,
  datesOpen,
  setDatesOpen,
}) {
  const columns = dataset.profile.columns;
  const numbers = columns.filter((c) => c.kind === "number");
  const dateColumn = columns.find((c) => c.kind === "date");
  const choices = dataset.values || {};
  const pickable = Object.keys(choices);
  const hasDates =
    dateColumn && plan.filters.some((f) => f.column === dateColumn.name);
  const otherFilters = plan.filters
    .map((f, i) => ({ f, i }))
    .filter(({ f }) => f.column !== dateColumn?.name);
  const setFilter = (index, next) =>
    change({
      ...plan,
      filters: plan.filters.map((f, j) => (j === index ? next : f)),
    });
  return (
    <div className="sentence-editor">
      <p className="sentence">
        <Pill
          label="What to calculate"
          value={plan.metric}
          onChange={(metric) =>
            change({
              ...plan,
              metric,
              measure:
                metric === "count_rows"
                  ? null
                  : plan.measure || numbers[0]?.name,
            })
          }
        >
          {numbers.length > 0 && (
            <>
              <option value="sum">Add up</option>
              <option value="mean">Average</option>
            </>
          )}
          <option value="count_rows">Count the rows</option>
        </Pill>
        {plan.metric !== "count_rows" && (
          <Pill
            label="Which numbers"
            value={plan.measure}
            onChange={(measure) => change({ ...plan, measure })}
          >
            {numbers.map((c) => (
              <option key={c.name}>{c.name}</option>
            ))}
          </Pill>
        )}
        <span>{plan.group_by ? "for each" : "for"}</span>
        <Pill
          label="Split by"
          value={plan.group_by}
          onChange={(group_by) =>
            change({
              ...plan,
              group_by: group_by || null,
              chart: group_by ? "bar" : "table",
            })
          }
        >
          <option value="">all rows together</option>
          {columns
            .filter((c) => c.kind !== "number" || c.name === plan.group_by)
            .map((c) => (
              <option key={c.name}>{c.name}</option>
            ))}
        </Pill>
        {dateColumn && (
          <span className="keep">
            <span>during</span>
            <Pill
              label="Which dates"
              value={hasDates ? "custom" : "all"}
              onChange={(v) => {
                if (v === "all") {
                  change({
                    ...plan,
                    filters: plan.filters.filter(
                      (f) => f.column !== dateColumn.name,
                    ),
                  });
                  setDatesOpen(false);
                } else setDatesOpen(true);
              }}
            >
              <option value="all">all dates</option>
              <option value="custom">
                {hasDates ? "chosen dates" : "dates I choose…"}
              </option>
            </Pill>
          </span>
        )}
      </p>

      {hasDates && !datesOpen && (
        <p className="date-summary">
          {describeConditions(
            plan.filters.filter((f) => f.column === dateColumn.name),
            columns,
          ).join(" · ")}
          <button className="link" onClick={() => setDatesOpen(true)}>
            Change dates
          </button>
        </p>
      )}
      {datesOpen && dateColumn && (
        <DateChooser
          dataset={dataset}
          plan={plan}
          dateColumn={dateColumn}
          change={change}
          onClose={() => setDatesOpen(false)}
        />
      )}

      {otherFilters.map(({ f, i }) => {
        const options = choices[f.column];
        if (f.operator === "eq" && options?.includes(String(f.value)))
          return (
            <p className="sentence condition" key={i}>
              <span>only where</span>
              <Pill
                label={`Condition ${i + 1} column`}
                value={f.column}
                onChange={(column) =>
                  setFilter(i, {
                    column,
                    operator: "eq",
                    value: choices[column][0],
                  })
                }
              >
                {pickable.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </Pill>
              <span>is</span>
              <Pill
                label={`Condition ${i + 1} value`}
                value={String(f.value)}
                onChange={(value) => setFilter(i, { ...f, value })}
              >
                {options.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </Pill>
              <button
                className="icon-button"
                aria-label={`Remove: ${f.column} is ${f.value}`}
                onClick={() =>
                  change({
                    ...plan,
                    filters: plan.filters.filter((_, j) => j !== i),
                  })
                }
              >
                <IconX size={19} />
              </button>
            </p>
          );
        return (
          <div className="callout neutral" key={i}>
            <IconInfoCircle size={19} />
            <span>
              Only where {describeConditions([f], columns)[0]}.{" "}
              <small>Set up in Advanced — switch there to change it.</small>
            </span>
          </div>
        );
      })}

      {pickable.length > 0 && plan.filters.length < 10 && (
        <button
          className="link add-condition"
          onClick={() =>
            change({
              ...plan,
              filters: [
                ...plan.filters,
                {
                  column: pickable[0],
                  operator: "eq",
                  value: choices[pickable[0]][0],
                },
              ],
            })
          }
        >
          <IconPlus size={17} />
          Only include some rows
          <small>
            e.g. only {pickable[0]} “{choices[pickable[0]][0]}”
          </small>
        </button>
      )}
    </div>
  );
}

export function CheckView({
  dataset,
  plan,
  request,
  changePlan,
  manualStart,
  preview,
  preparing,
  prepareError,
  busy,
  onBack,
  onConfirm,
}) {
  const [datesOpen, setDatesOpen] = useState(false);
  useEffect(() => setDatesOpen(false), [dataset]);
  const columns = dataset.profile.columns;
  const missing =
    plan.metric !== "count_rows"
      ? columns.find((c) => c.name === plan.measure)?.missing || 0
      : 0;
  const ready = preview && !preparing && !busy && !datesOpen;
  return (
    <section className="view">
      <header className="view-header">
        <h1>Is this what you want?</h1>
        <p className="lede">
          Click any highlighted word to change it. Nothing is calculated until
          you say so.
        </p>
      </header>

      {manualStart && (
        <div className="callout info">
          <IconInfoCircle size={20} />
          <span>
            Set the highlighted words so they match your question. We started
            you with a common calculation.
          </span>
        </div>
      )}

      <div className="card check-card">
        <span className="eyebrow">Your question</span>
        <h2 className="question-title">{capitalise(request)}</h2>
        <GuidedMethod
          dataset={dataset}
          plan={plan}
          change={changePlan}
          datesOpen={datesOpen}
          setDatesOpen={setDatesOpen}
        />
        {missing > 0 && (
          <div className="callout warning">
            <IconAlertTriangle size={19} />
            <span>
              {missing} {missing === 1 ? "row has" : "rows have"} an empty{" "}
              {plan.measure} cell. {missing === 1 ? "It" : "They"} will be
              skipped, not counted as zero.
            </span>
          </div>
        )}
        <details className="fold">
          <summary>How will this be calculated?</summary>
          <p>{describePlan(plan, columns)}</p>
          <ul>
            {plan.filters.length > 0 && (
              <li>
                {plan.filters.length > 1
                  ? "A row is used only if it matches every condition. "
                  : ""}
                Rows that are empty in a condition’s column are left out.
              </li>
            )}
            {plan.group_by && (
              <li>
                Rows with an empty {plan.group_by} are kept together as their
                own group.
              </li>
            )}
            <li>
              Your file is never changed. Everything runs on this computer.
            </li>
          </ul>
        </details>
      </div>

      {prepareError && (
        <div className="callout error" role="alert">
          <IconAlertTriangle size={19} />
          <span>{prepareError}</span>
        </div>
      )}
      <div className="action-bar">
        <button className="button ghost" onClick={onBack}>
          <IconArrowLeft size={19} />
          Back
        </button>
        <span className="status" role="status">
          {datesOpen
            ? "Finish choosing dates first"
            : preparing
              ? "Checking…"
              : preview
                ? "Ready"
                : ""}
        </span>
        <button
          className="button primary large"
          disabled={!ready}
          onClick={onConfirm}
        >
          {busy ? "Calculating…" : "Yes, calculate"}
          {!busy && <IconArrowRight size={19} />}
        </button>
      </div>
    </section>
  );
}

// Translate the engine's technical warnings into everyday words.
export function plainWarning(warning, plan, rows) {
  if (warning.startsWith("Missing measurements were excluded")) {
    const skipped = rows.reduce(
      (n, r) => n + Math.max(0, (r.row_count || 0) - (r.valid_count || 0)),
      0,
    );
    return `${skipped || "Some"} empty ${plan.measure} ${skipped === 1 ? "cell was" : "cells were"} skipped, not counted as zero.`;
  }
  return warning;
}

export function AnswerView({
  run,
  columns,
  busy,
  onAskAnother,
  onChange,
  onReplay,
}) {
  const { record, plan, rows } = run;
  const [view, setView] = useState("chart");
  const headline = answerHeadline(plan, rows);
  const labels = resultLabels(plan);
  const canChart = plan.group_by && rows.length > 1;
  const showChart = canChart && view === "chart";
  return (
    <section className="view">
      <header className="view-header">
        <span className="saved-tag">
          <IconCheck size={16} />
          Answer saved
        </span>
        <h1>{capitalise(record.request)}</h1>
      </header>

      <div className="answer-card">
        <p className="answer-lead">{headline.lead}</p>
        {headline.detail && <p className="answer-detail">{headline.detail}</p>}
        <p className="answer-meta">
          Based on {record.rows_after_filter.toLocaleString()} of{" "}
          {record.rows_before.toLocaleString()} rows ·{" "}
          {describePlan(plan, columns)}
        </p>
      </div>

      {record.replay_of && (
        <div className="callout success">
          <IconCheck size={19} />
          <span>
            Double-checked: recalculating from your original file gave exactly
            the same result.
          </span>
        </div>
      )}
      {rows.length > 0 &&
        record.warnings.map((w, i) => (
          <div className="callout warning" key={i}>
            <IconAlertTriangle size={19} />
            <span>{plainWarning(w, plan, rows)}</span>
          </div>
        ))}

      {rows.length > 0 && (
        <div className="card result-card">
          {canChart && (
            <div className="segmented" role="group" aria-label="Show as">
              <button
                aria-pressed={view === "chart"}
                onClick={() => setView("chart")}
              >
                <IconChartBar size={17} />
                Chart
              </button>
              <button
                aria-pressed={view === "table"}
                onClick={() => setView("table")}
              >
                <IconTable size={17} />
                Table
              </button>
            </div>
          )}
          {showChart ? (
            <ResultChart rows={rows} valueLabel={labels.value} />
          ) : (
            <DataTable rows={rows} columns={run.columns} labels={labels} />
          )}
        </div>
      )}

      <div className="answer-actions">
        <button
          className={`button ${rows.length ? "primary" : "secondary"}`}
          onClick={onAskAnother}
        >
          Ask another question
        </button>
        <button
          className={`button ${rows.length ? "secondary" : "primary"}`}
          onClick={onChange}
        >
          <IconPencil size={18} />
          Change this question
        </button>
        <button className="button secondary" onClick={onReplay} disabled={busy}>
          <IconRefresh size={18} />
          Double-check
        </button>
        <a
          className="button secondary"
          href={`/api/runs/${record.run_id}/download?kind=result`}
        >
          <IconDownload size={18} />
          Download table
        </a>
      </div>

      <details className="fold">
        <summary>How did we get this?</summary>
        <ul>
          <li>{describePlan(plan, columns)}</li>
          <li>
            {record.rows_after_filter.toLocaleString()} of{" "}
            {record.rows_before.toLocaleString()} rows matched.
          </li>
          {plan.metric !== "count_rows" && (
            <li>
              Empty {plan.measure} cells were skipped — compare “Matching rows”
              and “Values used” in the table.
            </li>
          )}
          <li>
            Calculated on this computer, {dateTimeLabel(record.created_at)}.
          </li>
          <li>
            “Change this question” makes a new copy, so this answer stays saved.
            “Double-check” recalculates from the original file and confirms the
            numbers match.
          </li>
        </ul>
        <div className="fold-links">
          <a href={`/api/runs/${record.run_id}/download?kind=recipe`}>
            <IconDownload size={16} />
            Download the recipe
          </a>
          <a href={`/api/runs/${record.run_id}/download?kind=bundle`}>
            <IconDownload size={16} />
            Download everything (file, settings and result)
          </a>
        </div>
      </details>
    </section>
  );
}
