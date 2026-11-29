import { useEffect, useState } from "react";
import {
  IconChevronDown,
  IconChevronLeft,
  IconChevronRight,
} from "@tabler/icons-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { fmt, KIND_WORDS } from "./lib.js";

export function DataTable({ rows, columns, labels = {}, pageSize = 25 }) {
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [rows]);
  const pages = Math.ceil(rows.length / pageSize);
  return (
    <div className="table-wrap">
      <div className="table-scroll" tabIndex="0" aria-label="Data table">
        <table>
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c}>{labels[c] || c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows
              .slice(page * pageSize, (page + 1) * pageSize)
              .map((row, i) => (
                <tr key={i}>
                  {columns.map((c) => (
                    <td
                      key={c}
                      className={typeof row[c] === "number" ? "numeric" : ""}
                    >
                      {fmt(row[c])}
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
        {!rows.length && <p className="empty-table">No rows to show.</p>}
      </div>
      {pages > 1 && (
        <div className="pagination">
          <span>
            {(page * pageSize + 1).toLocaleString()}–
            {Math.min((page + 1) * pageSize, rows.length).toLocaleString()} of{" "}
            {rows.length.toLocaleString()}
          </span>
          <button
            className="icon-button"
            aria-label="Previous page"
            disabled={!page}
            onClick={() => setPage(page - 1)}
          >
            <IconChevronLeft size={18} />
          </button>
          <button
            className="icon-button"
            aria-label="Next page"
            disabled={page + 1 >= pages}
            onClick={() => setPage(page + 1)}
          >
            <IconChevronRight size={18} />
          </button>
        </div>
      )}
    </div>
  );
}

export function Pill({ label, value, onChange, children }) {
  return (
    <span className="pill">
      <select
        aria-label={label}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
      >
        {children}
      </select>
      <IconChevronDown size={18} aria-hidden="true" />
    </span>
  );
}

export function ResultChart({ rows, valueLabel }) {
  const data = rows.slice(0, 50).map((r, i) => ({
    ...r,
    key: i,
    label: r.group == null ? "(empty)" : fmt(r.group),
  }));
  return (
    <div className="chart">
      <ResponsiveContainer width="100%" height={280}>
        <BarChart
          data={data}
          margin={{ top: 16, right: 12, bottom: 4, left: 4 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            vertical={false}
            stroke="#e7e6e1"
          />
          <XAxis
            dataKey="key"
            tickFormatter={(key) => data[key]?.label}
            tickLine={false}
            axisLine={false}
            interval={0}
            tick={{ fill: "#6b6a64", fontSize: 12 }}
          />
          <YAxis
            tickLine={false}
            axisLine={false}
            width={64}
            tickFormatter={(v) => v.toLocaleString()}
            tick={{ fill: "#6b6a64", fontSize: 12 }}
          />
          <Tooltip
            cursor={{ fill: "#f2f1ec" }}
            labelFormatter={(key) => data[key]?.label}
            formatter={(v) => [fmt(v), valueLabel]}
          />
          <Bar
            dataKey="value"
            fill="#0e6b5c"
            radius={[5, 5, 0, 0]}
            maxBarSize={72}
          />
        </BarChart>
      </ResponsiveContainer>
      {rows.length > 50 && (
        <p className="hint">
          The chart shows the first 50 groups. The table and download include
          all of them.
        </p>
      )}
    </div>
  );
}

export function ColumnChips({ columns }) {
  return (
    <ul className="column-chips" aria-label="Columns in this file">
      {columns.map((c) => (
        <li key={c.name}>
          <strong>{c.name}</strong>
          <small>
            {KIND_WORDS[c.kind]}
            {c.missing ? ` · ${c.missing} empty` : ""}
          </small>
        </li>
      ))}
    </ul>
  );
}
