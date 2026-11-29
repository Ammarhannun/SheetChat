import { useEffect, useState } from "react";
import {
  IconCheck,
  IconFileSpreadsheet,
  IconFolder,
  IconPlus,
  IconRestore,
  IconX,
} from "@tabler/icons-react";
import { api } from "./lib.js";
import { FileSummary } from "./Chat.jsx";
import { DataTable } from "./components.jsx";

export function SessionWelcome({
  busy,
  onCreate,
  onPick,
  onExample,
  sessions,
  onOpen,
}) {
  return (
    <main className="session-welcome">
      <section className="welcome">
        <p className="welcome-hi">Your data has a story.</p>
        <h1>Let’s find it together.</h1>
        <p className="lede">
          Start a session, bring your CSV files and ask a question. Your work
          stays together, on your computer.
        </p>
        <button className="drop-zone" onClick={onPick} disabled={busy}>
          <span className="drop-icon">
            <IconFolder size={26} />
          </span>
          <span>
            <strong>Start with your CSV files</strong>
            <small>
              Choose one or several · or drop them here · up to 5 MB each
            </small>
          </span>
        </button>
        <div className="reply-actions">
          <button className="link" disabled={busy} onClick={onCreate}>
            Start an empty session
          </button>
          <button className="link" disabled={busy} onClick={onExample}>
            Try the sales example
          </button>
        </div>
        <ol className="how-it-works">
          {[
            ["Bring it together", "Several files. One saved session."],
            ["Find a starting point", "Questions suggested from your data."],
            ["See the story", "Clear answers you can check and share."],
          ].map(([title, detail], i) => (
            <li key={title}>
              <span>0{i + 1}</span>
              <strong>{title}</strong>
              <small>{detail}</small>
            </li>
          ))}
        </ol>
        {sessions.length > 0 && (
          <div className="welcome-files">
            <h2>Pick up where you left off</h2>
            <ul>
              {sessions.slice(0, 4).map((s) => (
                <li key={s.id}>
                  <button disabled={busy} onClick={() => onOpen(s.id)}>
                    <IconFolder size={20} />
                    <span>
                      <strong>{s.title}</strong>
                      <small>
                        {s.file_count} {s.file_count === 1 ? "file" : "files"} ·{" "}
                        {s.answer_count}{" "}
                        {s.answer_count === 1 ? "answer" : "answers"}
                      </small>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </main>
  );
}

export function SessionOverview({
  session,
  onGoal,
  onPick,
  onFiles,
  onCombine,
  busy,
}) {
  const originals = session.datasets.filter((d) => !d.origin);
  const rows = originals.reduce((n, d) => n + d.profile.rows, 0);
  const empty = originals.reduce(
    (n, d) => n + d.profile.columns.reduce((m, c) => m + c.missing, 0),
    0,
  );
  const answers = session.runs.length;
  return (
    <section className="session-overview">
      <div className="overview-heading">
        <div>
          <p className="glance-label">This session, at a glance</p>
          <p className="overview-copy">
            {originals.length
              ? "Everything you bring here belongs to one project."
              : "Add your first file to find a starting point."}
          </p>
        </div>
        <button
          className="button secondary small"
          disabled={busy}
          onClick={onPick}
        >
          <IconPlus size={16} />
          Add CSVs
        </button>
      </div>
      <div className="session-stats" aria-label="Session summary">
        {[
          [originals.length, "source files"],
          [rows, "rows in source files"],
          [empty, "empty cells"],
          [answers, "saved answers"],
        ].map(([value, label]) => (
          <div key={label}>
            <strong>{value.toLocaleString()}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <label className="goal-field">
        <span>What are you trying to understand?</span>
        <input
          aria-label="Session goal"
          disabled={busy}
          placeholder="Give this session a goal, in your own words…"
          maxLength={500}
          value={session.goal}
          onChange={(e) => onGoal(e.target.value)}
        />
      </label>
      <div className="overview-bottom">
        <p className="hint">
          {empty
            ? `${empty.toLocaleString()} empty cells may affect answers. Check the columns before calculating.`
            : originals.length
              ? "No empty cells found in the source files. Check what the columns mean before comparing."
              : "CSV files only. You can export an Excel sheet as CSV."}
        </p>
        {originals.length > 0 && (
          <button className="link" onClick={onFiles}>
            Explore files
          </button>
        )}
        {originals.length > 1 && (
          <button className="link" onClick={onCombine}>
            Use files together
          </button>
        )}
      </div>
    </section>
  );
}

export function SessionFiles({
  session,
  busy,
  onPick,
  onChoose,
  onToggle,
  onCombine,
}) {
  const archived = session.files.filter((f) => f.archived);
  return (
    <main className="session-content files-page">
      <div className="section-head">
        <div>
          <h2>Files in this session</h2>
          <p className="hint">
            Your original files stay unchanged. Combined views keep a record of
            their sources.
          </p>
        </div>
        <button className="button primary" disabled={busy} onClick={onPick}>
          <IconPlus size={17} />
          Add CSVs
        </button>
      </div>
      {session.datasets.length > 1 && (
        <div className="card combine-intro">
          <div>
            <h3>Some questions need more than one file.</h3>
            <p className="hint">
              Put matching tables together, or link two files by a unique shared
              value. You’ll check the method first.
            </p>
          </div>
          <button className="button secondary" onClick={onCombine}>
            Use files together
          </button>
        </div>
      )}
      {!session.datasets.length && (
        <div className="empty-state">
          <IconFileSpreadsheet size={32} />
          <h3>No files yet</h3>
          <p>Add a CSV to start exploring this session.</p>
        </div>
      )}
      {session.datasets.map((d) => (
        <article className="session-file" key={d.profile.dataset_id}>
          <div className="section-head">
            <div>
              <h3>{d.profile.filename}</h3>
              {d.origin && <p className="hint">{d.origin.explanation}</p>}
            </div>
            <div className="reply-actions">
              <button
                className="button secondary small"
                disabled={busy}
                onClick={() => onChoose(d.profile.dataset_id)}
              >
                Ask about this
              </button>
              <button
                className="icon-button"
                aria-label={`Remove ${d.profile.filename} from session`}
                disabled={busy}
                onClick={() => onToggle(d.profile.dataset_id, true)}
              >
                <IconX size={17} />
              </button>
            </div>
          </div>
          <FileSummary dataset={d} />
        </article>
      ))}
      {archived.length > 0 && (
        <details className="fold">
          <summary>Removed files ({archived.length}) — restore anytime</summary>
          {archived.map((f) => (
            <div key={f.id} className="restore-row">
              <span>{f.filename}</span>
              <button
                className="button secondary small"
                onClick={() => onToggle(f.id, false)}
                disabled={busy}
              >
                <IconRestore size={16} />
                Restore
              </button>
            </div>
          ))}
        </details>
      )}
    </main>
  );
}

export function CombineFiles({ session, onBefore, onDone, onClose, onBusy }) {
  const choices = session.datasets.filter((d) => !d.origin);
  const [ids, setIds] = useState(
    choices.slice(0, 2).map((d) => d.profile.dataset_id),
  );
  const [method, setMethod] = useState("stack"),
    [key, setKey] = useState("");
  const [preview, setPreview] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [checked, setChecked] = useState(false);
  const selected = choices.filter((d) => ids.includes(d.profile.dataset_id));
  const keys =
    selected.length === 2
      ? selected[0].profile.columns.filter((c) =>
          selected[1].profile.columns.some(
            (b) => b.name === c.name && b.kind === c.kind,
          ),
        )
      : [];
  const signature = JSON.stringify([ids, method, key]);
  useEffect(() => {
    setPreview(null);
    setError("");
    setChecked(false);
  }, [signature]);
  async function review() {
    setBusy(true);
    onBusy(true);
    setError("");
    setPreview(null);
    try {
      await onBefore();
      setPreview(
        await api("/session/combine-preview", {
          session_id: session.id,
          dataset_ids: ids,
          method,
          key: key || null,
        }),
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
      onBusy(false);
    }
  }
  async function confirm() {
    setBusy(true);
    onBusy(true);
    setError("");
    try {
      const result = await api("/session/combine-confirm", {
        session_id: session.id,
        token: preview.token,
      });
      onDone(result);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
      onBusy(false);
    }
  }
  return (
    <section className="card combine-panel" aria-label="Use files together">
      <div className="section-head">
        <div>
          <p className="glance-label">Use files together</p>
          <h2>Choose how your files fit.</h2>
        </div>
        <button
          className="icon-button"
          aria-label="Close file combination"
          onClick={onClose}
          disabled={busy}
        >
          <IconX size={20} />
        </button>
      </div>
      <p className="hint">
        This creates a separate combined view. Your originals stay in the
        session.
      </p>
      <fieldset disabled={busy}>
        <legend>1. Choose source files</legend>
        <div className="combine-choices">
          {choices.map((d) => (
            <label key={d.profile.dataset_id}>
              <input
                type="checkbox"
                checked={ids.includes(d.profile.dataset_id)}
                onChange={(e) =>
                  setIds(
                    e.target.checked
                      ? [...ids, d.profile.dataset_id]
                      : ids.filter((id) => id !== d.profile.dataset_id),
                  )
                }
              />
              <span>
                {d.profile.filename}
                <small>{d.profile.rows.toLocaleString()} rows</small>
              </span>
            </label>
          ))}
        </div>
        <label className="field">
          <span className="field-label">2. How should they fit?</span>
          <select
            aria-label="Combination method"
            value={method}
            onChange={(e) => setMethod(e.target.value)}
          >
            <option value="stack">Put rows together (same columns)</option>
            <option value="link">Link matching rows (two files)</option>
          </select>
        </label>
        {method === "link" && (
          <label className="field">
            <span className="field-label">Shared linking column</span>
            <select
              aria-label="Linking column"
              value={key}
              onChange={(e) => setKey(e.target.value)}
            >
              <option value="">Choose a column</option>
              {keys.map((c) => (
                <option key={c.name}>{c.name}</option>
              ))}
            </select>
            <span className="hint">
              Values must be unique and non-empty in each file. Only exact
              matches are kept.
            </span>
          </label>
        )}
      </fieldset>
      {error && (
        <p className="callout error" role="alert">
          {error}
        </p>
      )}
      {!preview && (
        <button
          className="button primary"
          onClick={review}
          disabled={
            busy ||
            ids.length < 2 ||
            ids.length > 10 ||
            (method === "link" && (!key || ids.length !== 2))
          }
        >
          {busy ? "Checking files…" : "Review combination"}
        </button>
      )}
      {preview && (
        <div className="combine-preview">
          <h3>3. Check this before continuing</h3>
          <p>{preview.origin.explanation}</p>
          {preview.origin.warnings.map((w) => (
            <p className="callout warning" key={w}>
              {w}
            </p>
          ))}
          <DataTable
            rows={preview.dataset.rows.slice(0, 5)}
            columns={preview.dataset.profile.columns.map((c) => c.name)}
            pageSize={5}
          />
          <label className="check-confirm">
            <input
              type="checkbox"
              checked={checked}
              onChange={(e) => setChecked(e.target.checked)}
            />
            <span>
              I checked that these files belong together and the measurements
              use the same units.
            </span>
          </label>
          <button
            className="button primary"
            disabled={!checked || busy}
            onClick={confirm}
          >
            <IconCheck size={17} />
            {busy ? "Adding…" : "Create combined view"}
          </button>
        </div>
      )}
    </section>
  );
}
