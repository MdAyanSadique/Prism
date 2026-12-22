import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Triangle,
  Database,
  ArrowUpRight,
  LogOut,
  ShieldCheck,
  Sparkles,
  History,
  ChartColumn,
  Clock3,
  Command,
  Download,
} from "lucide-react";
import "./style.css";
import Trend from "./Trend";

const routes = {
  examples: "Fixed phrase",
  rules: "Local rules",
  ollama: "Ollama",
};
const ideas = [
  "Revenue by month",
  "Orders by region",
  "Average order value by category",
  "Profit by region",
];
const brand = (
  <strong className="brand">
    <Triangle size={24} strokeWidth={3} />
    Prism
  </strong>
);
async function api(key, path, payload) {
  const res = await fetch("/api/" + path, {
    method: payload ? "POST" : "GET",
    headers: {
      Authorization: "Bearer " + key,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check the question length.",
    );
  return data;
}
function App() {
  const [user, setUser] = useState(null),
    [error, err] = useState("");
  async function login(e) {
    e.preventDefault();
    const key = e.target.elements.key.value.trim();
    try {
      const profile = await api(key, "me");
      err("");
      setUser({ ...profile, key });
    } catch (ex) {
      err(ex.message);
    }
  }
  if (user) return <Workspace user={user} exit={() => setUser(null)} />;
  return (
    <main className="login">
      <form onSubmit={login}>
        {brand}
        <h1>Sales workspace</h1>
        <p>Use your Analyst or Finance key to explore the 2025 demo dataset.</p>
        <label>
          Access key
          <input
            name="key"
            required
            type="password"
            placeholder="Paste your demo key"
          />
        </label>
        <button className="primary">
          Open workspace <ArrowUpRight />
        </button>
        <p role="alert">{error}</p>
      </form>
    </main>
  );
}
function Workspace({ user, exit }) {
  const [page, go] = useState("Explore"),
    [question, ask] = useState(ideas[0]),
    [engine, choose] = useState("examples");
  const [answer, set] = useState(null),
    [busy, wait] = useState(false),
    [error, err] = useState(""),
    [logs, log] = useState([]);
  async function run(q) {
    wait(true);
    err("");
    ask(q);
    set(null);
    try {
      set(await api(user.key, "query", { question: q, engine }));
    } catch (ex) {
      err(ex.message);
    } finally {
      wait(false);
    }
  }
  async function history() {
    go("Activity");
    err("");
    log([]);
    try {
      log(await api(user.key, "activity"));
    } catch (ex) {
      err(ex.message);
    }
  }
  return (
    <>
      <header>
        {brand}
        <nav>
          <button
            className={page === "Explore" ? "on" : ""}
            onClick={() => {
              go("Explore");
              err("");
            }}
          >
            <Command />
            Explore
          </button>
          <button
            disabled={busy}
            className={page === "Activity" ? "on" : ""}
            onClick={history}
          >
            <History />
            Activity
          </button>
        </nav>
        <span className="role">
          <ShieldCheck />
          {user.role}
        </span>
        <button aria-label="Sign out" title="Sign out" onClick={exit}>
          <LogOut />
        </button>
      </header>
      <main>
        <div className="line">
          <span className="eyebrow">
            <Database />
            RETAIL ORDERS &nbsp; / &nbsp; 2025
          </span>
          <span>12,000 synthetic orders · INR</span>
        </div>
        {page === "Explore" ? (
          <>
            <h1>Ask your data</h1>
            <form
              className="query"
              onSubmit={(e) => {
                e.preventDefault();
                run(question);
              }}
            >
              <input
                required
                maxLength="400"
                placeholder="Ask about orders, revenue or profit"
                aria-label="Question"
                disabled={busy}
                value={question}
                onChange={(e) => {
                  ask(e.target.value);
                  set(null);
                  err("");
                }}
              />
              <div className="line">
                <span>
                  <Sparkles />
                  <select
                    aria-label="Engine"
                    disabled={busy}
                    value={engine}
                    onChange={(e) => {
                      choose(e.target.value);
                      set(null);
                      err("");
                    }}
                  >
                    <option value="examples">Examples · fixed phrases</option>
                    <option value="ollama">Hybrid · {user.model}</option>
                  </select>
                </span>
                <button disabled={busy || !question.trim()} className="primary">
                  {busy ? "Running…" : "Run query"}
                  <ArrowUpRight />
                </button>
              </div>
            </form>
            <div className="ideas">
              {ideas.map((q) => (
                <button disabled={busy} key={q} onClick={() => run(q)}>
                  {q}
                </button>
              ))}
            </div>
            {answer ? (
              <Result a={answer} />
            ) : (
              !error && (
                <section className="empty">
                  <ChartColumn size={34} />
                  <h2>
                    {busy
                      ? "Computing your answer…"
                      : "Explore sales performance"}
                  </h2>
                  <p>
                    Choose a suggestion to run it. For a regional breakdown, try
                    “Orders by category in South”.
                  </p>
                  <p>
                    Use Hybrid for flexible wording. Profit requires Finance
                    access.
                  </p>
                </section>
              )
            )}
          </>
        ) : (
          <Activity logs={logs} />
        )}
        {error && <section role="alert">{error}</section>}
      </main>
    </>
  );
}
function Result({ a }) {
  const [view, show] = useState("Chart");
  const { data, plan: p, event: e } = a;
  const fmt = (v) =>
    v == null
      ? "No data"
      : (p.metric === "orders" ? "" : "₹") + v.toLocaleString("en-IN");
  const max = Math.max(...data.map((x) => x[1]), 1);
  const csv = [[p.group, p.metric], ...data].map((r) => r.join(",")).join("\n");
  return (
    <section className="result">
      <div className="line">
        <h2>
          {p.metric}
          {p.group !== "total" ? " by " + p.group : ""}
        </h2>
        <div className="tabs">
          {["Chart", "Table", "SQL", "Trace"].map((t) => (
            <button
              key={t}
              aria-pressed={view === t}
              className={view === t ? "active" : ""}
              onClick={() => show(t)}
            >
              {t}
            </button>
          ))}
        </div>
      </div>
      <p>
        {[p.region, p.category, p.month]
          .filter((v) => v !== "all")
          .join(" · ") || "All orders"}{" "}
        · {routes[e.route]}
        {e.adjusted ? " + corrections" : ""} ·{" "}
        {p.group === "total" ? "Single total" : "Up to " + p.limit + " rows"}
      </p>
      {view === "Trace" ? (
        <Trace event={e} sql={a.sql} />
      ) : view === "SQL" ? (
        <pre>
          {a.sql.replace(
            / (FROM|JOIN|WHERE|GROUP BY|ORDER BY|LIMIT) /g,
            "\n$1 ",
          )}
          {"\n\nParameters  " + JSON.stringify(a.args)}
        </pre>
      ) : !data.length ? (
        <p>No matching orders</p>
      ) : view === "Table" ? (
        <table>
          <thead>
            <tr>
              <th>{p.group}</th>
              <th>{p.metric}</th>
            </tr>
          </thead>
          <tbody>
            {data.map(([k, v]) => (
              <tr key={k}>
                <td>{k}</td>
                <td>{fmt(v)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : p.group === "total" ? (
        <div className="big">{fmt(data[0][1])}</div>
      ) : p.group === "month" && data.length > 1 ? (
        <Trend
          key={JSON.stringify(data)}
          data={data}
          metric={p.metric}
          fmt={fmt}
        />
      ) : (
        <div className="bars">
          {data.map(([k, v]) => (
            <div className="bar" key={k}>
              <span>{k}</span>
              <div>
                <i style={{ width: (v / max) * 100 + "%" }} />
              </div>
              <b>{fmt(v)}</b>
            </div>
          ))}
        </div>
      )}
      <footer className="line">
        <span>
          <Clock3 />
          {e.ms} ms · {e.status} · {data.length}{" "}
          {data.length === 1 ? "row" : "rows"}
        </span>
        <a
          href={"data:text/csv;charset=utf-8," + encodeURIComponent(csv)}
          download="prism.csv"
        >
          <Download />
          Export CSV
        </a>
      </footer>
    </section>
  );
}
function Trace({ event: e, sql }) {
  const joins = (sql.match(/ JOIN /g) || []).length;
  const rows = [
    [
      "01",
      "Interpret question",
      routes[e.route] + (e.adjusted ? " with rule corrections" : ""),
      e.planning_ms + " ms",
    ],
    [
      "02",
      "Validate query",
      e.role + " · read-only · " + joins + (joins === 1 ? " join" : " joins"),
      "SQLGlot",
    ],
    [
      "03",
      "Check Redis",
      e.status === "cached" ? "Hit · database skipped" : "Miss · execute query",
      e.cache_ms + " ms",
    ],
    [
      "04",
      "PostgreSQL",
      e.cost != null
        ? "Estimated cost " + e.cost + " units"
        : "No database call",
      e.database_ms != null ? e.database_ms + " ms" : "—",
    ],
  ];
  return (
    <div className="trace">
      {rows.map(([n, title, desc, detail]) => (
        <div key={n}>
          <small>{n}</small>
          <div>
            <b>{title}</b>
            <span>{desc}</span>
          </div>
          <strong>{detail}</strong>
        </div>
      ))}
      <p>
        Database time includes connecting, checking the plan and reading rows.
        Cost units are planner estimates. Total time also includes application
        overhead.
      </p>
    </div>
  );
}
function Activity({ logs }) {
  const times = logs.map((l) => l.ms).sort((a, b) => a - b);
  return (
    <>
      <h1>Query activity</h1>
      <section>
        <h2>Last {logs.length} requests</h2>
        <div className="stats">
          {[
            ["Ollama calls", logs.filter((l) => l.route === "ollama").length],
            ["Local rules", logs.filter((l) => l.route === "rules").length],
            [
              "Fixed phrases",
              logs.filter((l) => l.route === "examples").length,
            ],
          ].map(([k, v]) => (
            <div key={k}>
              <small>{k}</small>
              <b>{v}</b>
            </div>
          ))}
        </div>
        <p>
          Current role · {logs.filter((l) => l.status === "cached").length}{" "}
          cache hits · {logs.filter((l) => l.status === "denied").length} denied
          · p95 {times[Math.ceil(times.length * 0.95) - 1] ?? "—"} ms
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Local time",
                  "Metric",
                  "Group",
                  "Planner",
                  "Status",
                  "Time",
                ].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {logs.map((l, i) => (
                <tr key={i}>
                  <td>{new Date(l.at).toLocaleString()}</td>
                  <td>{l.metric || "—"}</td>
                  <td>{l.group || "—"}</td>
                  <td>{routes[l.route] || "—"}</td>
                  <td>{l.status}</td>
                  <td>{l.ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
createRoot(document.querySelector("#root")).render(<App />);
