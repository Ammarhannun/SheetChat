import { useEffect, useRef, useState } from "react";
import {
  IconAlertTriangle,
  IconArrowUp,
  IconChartBar,
  IconCheck,
  IconDownload,
  IconFileSpreadsheet,
  IconLock,
  IconPencil,
  IconPhoto,
  IconRefresh,
  IconTable,
  IconX,
} from "@tabler/icons-react";
import {
  answerHeadline,
  capitalise,
  dateTimeLabel,
  describePlan,
  downloadChartImage,
  fmt,
  KIND_WORDS,
  resultLabels,
} from "./lib.js";
import { DataTable } from "./components.jsx";
import { GuidedMethod, plainWarning } from "./Guided.jsx";

const plural = (n, word) =>
  `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`;

export function Logo() {
  return (
    <span className="logo" aria-hidden="true">
      <i />
      <i />
      <i />
      <i />
    </span>
  );
}

// First screen: one clear thing to do.
export function Welcome({ busy, onPick, onTryExample }) {
  return (
    <section className="welcome">
      <p className="welcome-hi">Hi there</p>
      <h1>Ask your spreadsheet a question.</h1>
      <p className="lede">
        Open a CSV file and ask in your own words. You’ll see exactly what will
        be worked out before anything happens.
      </p>
      <button className="drop-zone" onClick={onPick} disabled={busy}>
        <span className="drop-icon">
          <IconFileSpreadsheet size={24} />
        </span>
        <span>
          <strong>Open a CSV file</strong>
          <small>
            Click here, or drag the file onto this window · up to 5 MB
          </small>
        </span>
      </button>
      <button
        className="link welcome-alt"
        onClick={onTryExample}
        disabled={busy}
      >
        No file? Try a shop sales example →
      </button>
      <ol className="how-it-works">
        {[
          ["Open", "Each file gets its own page, like a chat."],
          ["Ask", "“Which shop sold the most pens?”"],
          ["Confirm", "Check the plan, then say yes."],
        ].map(([title, text], i) => (
          <li key={title}>
            <span>0{i + 1}</span>
            <strong>{title}</strong>
            <small>{text}</small>
          </li>
        ))}
      </ol>
      <p className="welcome-privacy">
        <IconLock size={15} />
        Private: your files and the AI stay on this computer.
      </p>
    </section>
  );
}

// "Your file at a glance" for a fresh page.
export function FileSummary({ dataset }) {
  const { profile, rows } = dataset;
  const names = profile.columns.map((c) => c.name);
  return (
    <section className="card file-summary">
      <p className="glance-label">Your file at a glance</p>
      <p className="glance-title">
        {plural(profile.rows, "row")}, {plural(names.length, "column")}
      </p>
      <ul className="column-list">
        {profile.columns.map((c) => (
          <li key={c.name}>
            <strong>{c.name}</strong>
            <small>
              {dataset.values?.[c.name]
                ? dataset.values[c.name].slice(0, 2).join(", ")
                : KIND_WORDS[c.kind]}
              {c.missing ? ` · ${c.missing} empty` : ""}
            </small>
          </li>
        ))}
      </ul>
      <details className="fold">
        <summary>See the first rows</summary>
        <DataTable rows={rows.slice(0, 5)} columns={names} pageSize={5} />
      </details>
    </section>
  );
}

// Simple horizontal bars: easier to read than a column chart for beginners.
function BarList({ rows }) {
  const shown = rows
    .filter((r) => r.value != null)
    .sort((a, b) => b.value - a.value)
    .slice(0, 12);
  const max = Math.max(...shown.map((r) => Math.abs(r.value)), 0);
  const top = Math.max(...shown.map((r) => r.value));
  return (
    <div className="bar-list">
      {shown.map((r, i) => (
        <div className="bar-row" key={i}>
          <span
            className="bar-label"
            title={r.group == null ? "(empty)" : fmt(r.group)}
          >
            {r.group == null ? "(empty)" : fmt(r.group)}
          </span>
          <span className="bar-track">
            <span
              className={`bar-fill${r.value === top ? " top" : ""}`}
              style={{
                width: `${max ? Math.max((Math.abs(r.value) / max) * 100, 1.5) : 0}%`,
              }}
            />
          </span>
          <span className="bar-value">{fmt(r.value)}</span>
        </div>
      ))}
      {rows.length > shown.length && (
        <p className="hint">
          Showing the top {shown.length}. Switch to Table to see all{" "}
          {rows.length}.
        </p>
      )}
    </div>
  );
}

export function SuggestionChips({ dataset, onChoose, compact }) {
  return (
    <div className={`chips${compact ? " compact" : ""}`}>
      {!compact && <span className="chips-label">Try asking</span>}
      {dataset.suggestions.map((s) => (
        <button key={s.title} className="chip" onClick={() => onChoose(s)}>
          {capitalise(s.title)}
        </button>
      ))}
    </div>
  );
}

function Bubble({ children }) {
  return (
    <div className="bubble-row">
      <p className="bubble">{children}</p>
    </div>
  );
}

// The proposed calculation, shown back in plain words to confirm or edit.
export function DraftCard({
  dataset,
  draft,
  plan,
  changePlan,
  preview,
  preparing,
  prepareError,
  busy,
  onConfirm,
  onCancel,
  onSetUpMyself,
}) {
  const [datesOpen, setDatesOpen] = useState(false);
  useEffect(() => setDatesOpen(false), [draft.key]);
  const columns = dataset.profile.columns;

  if (draft.failed)
    return (
      <>
        <Bubble>{draft.request}</Bubble>
        <div className="card reply">
          <p className="reply-label">
            <Logo />I couldn’t work that out
          </p>
          <p>{draft.failed}</p>
          <div className="reply-actions">
            <button className="button primary" onClick={onSetUpMyself}>
              Choose the settings myself
            </button>
            <button className="button ghost" onClick={onCancel}>
              Never mind
            </button>
          </div>
        </div>
      </>
    );

  const missing =
    plan.metric !== "count_rows"
      ? columns.find((c) => c.name === plan.measure)?.missing || 0
      : 0;
  const ready = preview && !preparing && !busy && !datesOpen;
  return (
    <>
      {!draft.conversationId && <Bubble>{draft.request}</Bubble>}
      <div className="card reply draft">
        <p className="reply-label">
          <Logo />
          {draft.manual ? "Set it up here" : "Here’s what I can work out"}
        </p>
        <GuidedMethod
          dataset={dataset}
          plan={plan}
          change={changePlan}
          datesOpen={datesOpen}
          setDatesOpen={setDatesOpen}
        />
        <p className="tap-hint">
          <IconPencil size={14} />
          Tap a yellow word to change it.
        </p>
        {draft.notes?.length > 0 && (
          <ul className="notes">
            {draft.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        )}
        {missing > 0 && (
          <ul className="notes">
            <li>
              In this file, {plural(missing, "row")}{" "}
              {missing === 1 ? "has" : "have"} an empty {plan.measure} cell.
              Matching rows without a value will be skipped, not counted as
              zero.
            </li>
          </ul>
        )}
        {prepareError && (
          <div className="callout error" role="alert">
            <IconAlertTriangle size={19} />
            <span>{prepareError}</span>
          </div>
        )}
        <div className="reply-actions">
          <button
            className="button primary"
            disabled={!ready}
            onClick={onConfirm}
          >
            <IconCheck size={18} />
            {busy ? "Working it out…" : "Yes, work it out"}
          </button>
          <button className="button ghost" onClick={onCancel}>
            Cancel
          </button>
          <span className="status" role="status">
            {datesOpen
              ? "Finish choosing dates first"
              : preparing
                ? "Checking…"
                : preview
                  ? "Nothing is worked out until you say yes"
                  : ""}
          </span>
        </div>
      </div>
    </>
  );
}

function AnswerCard({
  run,
  columns,
  busy,
  onReplay,
  onEdit,
  sessionId,
  onNext,
}) {
  const { record, plan, rows } = run;
  const [view, setView] = useState("chart");
  const headline = answerHeadline(plan, rows);
  const labels = resultLabels(plan);
  const canChart = plan.group_by && rows.length > 1;
  return (
    <div className="card reply answer">
      {record.replay_of ? (
        <div className="callout success">
          <IconCheck size={19} />
          <span>
            Double-checked: working it out again from your original file gave
            exactly the same result.
          </span>
        </div>
      ) : (
        <>
          <p className="answer-lead">{headline.lead}</p>
          {headline.detail && (
            <p className="answer-detail">{headline.detail}</p>
          )}
        </>
      )}
      <p className="answer-meta">
        Used {record.rows_after_filter.toLocaleString()} of{" "}
        {plural(record.rows_before, "row")} · {describePlan(plan, columns)}
      </p>
      <p className="source-note">
        Source:{" "}
        {run.origin ? run.origin.filenames.join(" + ") : record.source_filename}
      </p>
      {run.origin && (
        <details className="fold">
          <summary>How these files were used together</summary>
          <p>{run.origin.explanation}</p>
          {run.origin.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
        </details>
      )}
      {rows.length > 0 &&
        record.warnings.map((w, i) => (
          <div className="callout warning" key={i}>
            <IconAlertTriangle size={19} />
            <span>{plainWarning(w, plan, rows)}</span>
          </div>
        ))}
      {rows.length > 0 && !record.replay_of && (
        <>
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
          {canChart && view === "chart" ? (
            <BarList rows={rows} />
          ) : (
            <DataTable rows={rows} columns={run.columns} labels={labels} />
          )}
        </>
      )}
      <div className="reply-actions small">
        <button className="button secondary small" onClick={onEdit}>
          <IconPencil size={16} />
          Change and ask again
        </button>
        {!record.replay_of && (
          <button
            className="button secondary small"
            onClick={onReplay}
            disabled={busy}
          >
            <IconRefresh size={16} />
            Double-check
          </button>
        )}
        <a
          className="button secondary small"
          href={`/api/runs/${record.run_id}/download?kind=result`}
        >
          <IconDownload size={16} />
          Download table
        </a>
        {canChart && !record.replay_of && (
          <button
            className="button secondary small"
            onClick={() =>
              downloadChartImage({
                rows,
                title: headline.lead,
                subtitle: describePlan(plan, columns),
                valueLabel: labels.value,
              })
            }
          >
            <IconPhoto size={16} />
            Download chart
          </button>
        )}
      </div>
      {rows.length > 0 &&
        !record.replay_of &&
        plan.metric !== "count_rows" &&
        onNext && (
          <div className="next-question">
            <p>
              A useful next check: how many records are behind these numbers?
            </p>
            <button
              className="link"
              onClick={() =>
                onNext({ ...plan, metric: "count_rows", measure: null })
              }
            >
              Check the record counts
            </button>
            <small>
              Differences show what happened in this data. They don’t tell us
              why.
            </small>
          </div>
        )}
      <details className="fold">
        <summary>How did we get this?</summary>
        <ul>
          <li>{describePlan(plan, columns)}</li>
          <li>
            {record.rows_after_filter.toLocaleString()} of{" "}
            {record.rows_before.toLocaleString()} rows matched.
          </li>
          <li>
            Worked out on this computer, {dateTimeLabel(record.created_at)}.
            Your file was not changed.
          </li>
        </ul>
        <div className="fold-links">
          <a href={`/api/runs/${record.run_id}/download?kind=recipe`}>
            <IconDownload size={16} />
            Download the recipe
          </a>
          <a
            href={`/api/runs/${record.run_id}/download?kind=bundle${sessionId ? `&session_id=${sessionId}` : ""}`}
          >
            <IconDownload size={16} />
            Download everything (file, settings and result)
          </a>
        </div>
      </details>
    </div>
  );
}

// One saved answer in the thread. Loads its result the first time it's shown.
export function ThreadItem({
  record,
  cache,
  load,
  columns,
  hideQuestion,
  ...actions
}) {
  const run = cache[record.run_id];
  useEffect(() => {
    if (!run) load(record.run_id);
  }, [run, record.run_id, load]);
  return (
    <div className="thread-item">
      {!hideQuestion && (
        <Bubble>
          {record.replay_of ? "Double-check this answer" : record.request}
        </Bubble>
      )}
      {run ? (
        <AnswerCard
          run={run}
          columns={columns}
          onReplay={() => actions.onReplay(record.run_id)}
          onEdit={() => actions.onEdit(run)}
          busy={actions.busy}
          sessionId={actions.sessionId}
          onNext={actions.onNext}
        />
      ) : (
        <div className="card reply loading-card">Loading…</div>
      )}
    </div>
  );
}

export function ChatExchange({ exchange, busy, onReview }) {
  return (
    <div className="thread-item">
      <Bubble>{exchange.request}</Bubble>
      <div className="card reply conversation-reply">
        <p className="reply-label">
          <Logo />
          Local AI · {exchange.planner.model}
        </p>
        <p className="conversation-text">{exchange.reply}</p>
        {exchange.plan && !exchange.run_id && (
          <button
            className="button secondary small"
            disabled={busy}
            onClick={onReview}
          >
            Review calculation
          </button>
        )}
      </div>
    </div>
  );
}

export function Composer({
  value,
  setValue,
  onSend,
  busy,
  disabled,
  filename,
  modelStatus,
  thinking,
}) {
  const box = useRef(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);
  const send = () => value.trim() && !busy && !disabled && onSend();
  return (
    <div className="composer-wrap">
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          ref={box}
          rows={1}
          value={value}
          maxLength={2000}
          placeholder={`Ask about ${filename || "this file"}…`}
          aria-label="Your question"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
        />
        <button
          className="send"
          type="submit"
          aria-label="Ask"
          disabled={!value.trim() || busy || disabled}
        >
          <IconArrowUp size={20} />
        </button>
      </form>
      <p className="composer-note">
        {thinking
          ? "Local AI is replying…"
          : modelStatus?.connected
            ? `${modelStatus.model} · runs on this computer. Review new calculations before running them.`
            : modelStatus?.message || "Checking the local AI connection…"}
      </p>
    </div>
  );
}

export function Dismissable({ message, onClose }) {
  return (
    <div className="callout error" role="alert">
      <IconAlertTriangle size={19} />
      <span>{message}</span>
      <button className="icon-button" aria-label="Dismiss" onClick={onClose}>
        <IconX size={17} />
      </button>
    </div>
  );
}
