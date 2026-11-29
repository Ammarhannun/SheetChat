import { useState } from "react";
import {
  IconArrowRight,
  IconBookmark,
  IconCheck,
  IconCopy,
  IconInfoCircle,
} from "@tabler/icons-react";
import { api, capitalise, dateTimeLabel } from "./lib.js";
import { DataTable } from "./components.jsx";

function Compare({ runs, busy, setError }) {
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const source = runs.find((r) => r.run_id === a)?.source_sha256;
  const matches = runs.filter(
    (r) => r.run_id !== a && r.source_sha256 === source,
  );
  const label = (r) => `${r.request} · ${dateTimeLabel(r.created_at)}`;
  return (
    <div className="card compare">
      <h2>Compare two analyses</h2>
      <p className="hint">
        Both must use the same source file. Numeric differences also need the
        same statistic, column and grouping.
      </p>
      <div className="compare-controls">
        <label className="field">
          <span className="field-label">A</span>
          <select
            value={a}
            onChange={(e) => {
              setA(e.target.value);
              setB("");
              setResult(null);
            }}
          >
            <option value="">Choose an analysis</option>
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {label(r)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="field-label">B</span>
          <select
            value={b}
            disabled={!a}
            onChange={(e) => {
              setB(e.target.value);
              setResult(null);
            }}
          >
            <option value="">
              {a && !matches.length
                ? "No other run uses this file"
                : "Choose an analysis"}
            </option>
            {matches.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {label(r)}
              </option>
            ))}
          </select>
        </label>
        <button
          className="button primary"
          disabled={!a || !b || busy || loading}
          onClick={() => {
            setLoading(true);
            setError("");
            api("/compare", { left: a, right: b })
              .then(setResult)
              .catch((e) => setError(e.message))
              .finally(() => setLoading(false));
          }}
        >
          Compare
        </button>
      </div>
      {result && (
        <div className="compare-result">
          <div className="callout info">
            <IconInfoCircle size={19} />
            <span>{result.explanation}</span>
          </div>
          {result.changes.length ? (
            <DataTable
              rows={result.changes}
              columns={["setting", "before", "after"]}
              labels={{ setting: "Setting", before: "A", after: "B" }}
            />
          ) : (
            <p className="hint">Both analyses use the same settings.</p>
          )}
          {result.differences && (
            <>
              <h3>Difference (B − A)</h3>
              <DataTable
                rows={result.differences}
                columns={[
                  "group",
                  "value_A",
                  "value_B",
                  "difference_B_minus_A",
                  "availability",
                ]}
                labels={{
                  group: "Group",
                  value_A: "A",
                  value_B: "B",
                  difference_B_minus_A: "B − A",
                  availability: "Present in",
                }}
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}

export function HistoryView({
  runs,
  advanced,
  busy,
  onOpen,
  onDuplicate,
  onHome,
  setError,
}) {
  return (
    <section className="view">
      <header className="view-header">
        <h1>{advanced ? "Saved analyses" : "Your saved answers"}</h1>
        <p className="lede">
          {advanced
            ? "Every confirmed run is kept with its source file, settings and result. Open, duplicate, replay or compare."
            : "Every answer you calculate is kept here, with the file it came from."}
        </p>
      </header>
      {!runs.length ? (
        <div className="card empty">
          <IconBookmark size={34} />
          <p>Nothing saved yet. Your first answer will appear here.</p>
          <button className="button primary" onClick={onHome}>
            Ask a question
          </button>
        </div>
      ) : (
        <>
          <ul className="history">
            {runs.map((r) => (
              <li key={r.run_id} className="card history-item">
                <div className="history-text">
                  <strong>{capitalise(r.request)}</strong>
                  <small>
                    {r.source_filename} · {dateTimeLabel(r.created_at)}
                    {advanced && ` · ${r.run_id.slice(0, 8)}`}
                    {r.replay_of && (
                      <span className="badge">
                        <IconCheck size={13} />
                        {advanced
                          ? `replay of ${r.replay_of.slice(0, 8)}`
                          : "double-checked"}
                      </span>
                    )}
                  </small>
                </div>
                <button
                  className="button secondary small"
                  disabled={busy}
                  onClick={() => onDuplicate(r.run_id)}
                >
                  <IconCopy size={16} />
                  {advanced ? "Duplicate" : "Change"}
                </button>
                <button
                  className="button primary small"
                  disabled={busy}
                  onClick={() => onOpen(r.run_id)}
                >
                  Open
                  <IconArrowRight size={16} />
                </button>
              </li>
            ))}
          </ul>
          {runs.length > 1 &&
            (advanced ? (
              <Compare runs={runs} busy={busy} setError={setError} />
            ) : (
              <p className="hint">
                Want to compare two answers side by side? Switch to Advanced.
              </p>
            ))}
        </>
      )}
    </section>
  );
}
