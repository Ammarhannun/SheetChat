import { useCallback, useEffect, useRef, useState } from "react";
import {
  IconFolder,
  IconLock,
  IconMoon,
  IconPlus,
  IconSun,
  IconPencil,
} from "@tabler/icons-react";
import "@fontsource-variable/figtree";
import { api, planTitle, describePlan } from "./lib.js";
import { Overview } from "./Overview.jsx";
import {
  ChatExchange,
  Composer,
  Dismissable,
  DraftCard,
  Logo,
  ThreadItem,
} from "./Chat.jsx";
import { AdvancedView } from "./Advanced.jsx";
import { HistoryView } from "./History.jsx";
import { SessionWelcome, SessionFiles, CombineFiles } from "./Sessions.jsx";

function initialTheme() {
  try {
    const saved = localStorage.getItem("sheetchat-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    /* Use the system setting. */
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

export function App() {
  const [sessions, setSessions] = useState([]),
    [session, setSession] = useState(null);
  const [activeId, setActiveId] = useState(null),
    [scope, setScope] = useState("session");
  const [mode, setMode] = useState("simple"),
    [view, setView] = useState("overview");
  const [overviewState, setOverviewState] = useState({ mode: "simple" });
  const [chatContext, setChatContext] = useState(null);
  const [chatFinding, setChatFinding] = useState(null);
  const [modelStatus, setModelStatus] = useState(null);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [plan, setPlan] = useState(null),
    [request, setRequest] = useState(""),
    [autoTitle, setAutoTitle] = useState(true);
  const [draft, setDraft] = useState(null),
    [run, setRun] = useState(null),
    [input, setInput] = useState("");
  const [cache, setCache] = useState({}),
    [clarification, setClarification] = useState(null);
  const [preview, setPreview] = useState(null),
    [prepareError, setPrepareError] = useState(""),
    [preparing, setPreparing] = useState(false),
    [nonce, setNonce] = useState(0);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [loaded, setLoaded] = useState(false);
  const [combine, setCombine] = useState(false),
    [dragging, setDragging] = useState(false),
    [privacyOpen, setPrivacyOpen] = useState(false);
  const [theme, setTheme] = useState(initialTheme),
    [saveState, setSaveState] = useState("Saved on this computer");
  const fileInput = useRef(null),
    snapshot = useRef(null),
    saveQueue = useRef(Promise.resolve()),
    lastSaved = useRef({});
  const datasets = session?.datasets || [];
  const dataset =
    datasets.find((d) => d.profile.dataset_id === activeId) || null;
  const findingSource = datasets.find(
    (d) => d.profile.dataset_id === chatFinding?.datasetId,
  );
  const focusedFinding = findingSource?.overview.findings?.find(
    (item) => item.id === chatFinding?.id,
  );
  useEffect(() => {
    if (mode === "advanced" && dataset && !plan) {
      const first = dataset.suggestions[0];
      setPlan(structuredClone(first.plan));
      setRequest(first.title);
      setAutoTitle(true);
    }
  }, [mode, dataset, plan]);
  const thread = session?.runs || [];
  const exchanges = session?.conversation || [];
  const linkedRuns = new Set(exchanges.map((e) => e.run_id).filter(Boolean));
  const timeline = [
    ...thread
      .filter((r) => !linkedRuns.has(r.run_id))
      .map((r) => ({ key: r.run_id, date: r.created_at, record: r })),
    ...exchanges.map((e) => ({
      key: e.id,
      date: e.created_at,
      exchange: e,
      record: thread.find((r) => r.run_id === e.run_id),
    })),
  ].sort((a, b) => a.date.localeCompare(b.date));
  const sentRequest =
    request.trim() ||
    (plan && dataset ? planTitle(plan, dataset.profile.columns) : "");

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => {
    if (combine)
      document
        .querySelector(".combine-panel")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [combine]);
  function chooseTheme(next) {
    setTheme(next);
    try {
      localStorage.setItem("sheetchat-theme", next);
    } catch {
      /* Still applies for this visit. */
    }
  }
  useEffect(() => {
    api("/sessions")
      .then(setSessions)
      .catch((e) => setError(e.message))
      .finally(() => setLoaded(true));
  }, []);
  const refreshModel = useCallback(
    () =>
      api("/model")
        .then(setModelStatus)
        .catch(() =>
          setModelStatus({
            connected: false,
            message: "Cannot reach the local app. Reopen SheetChat.",
          }),
        ),
    [],
  );
  useEffect(() => {
    refreshModel();
    const timer = setInterval(refreshModel, 30000);
    return () => clearInterval(timer);
  }, [refreshModel]);

  // Only workspace metadata is saved here. CSV copies and immutable answer bundles
  // are preserved separately on disk, including sessions without any answers.
  snapshot.current = session
    ? {
        session_id: session.id,
        title: session.title,
        goal: session.goal,
        workspace: {
          navigationVersion: 2,
          overview: overviewState,
          chatContext,
          chatFinding,
          activeId,
          scope,
          mode,
          view,
          plan,
          request,
          autoTitle,
          draft,
          input,
          clarification,
          runId: run?.record.run_id || null,
        },
      }
    : null;
  const snapshotJSON = JSON.stringify(snapshot.current);
  function persist() {
    const body = snapshot.current && structuredClone(snapshot.current);
    if (!body) return saveQueue.current.catch(() => {});
    const serialised = JSON.stringify(body);
    if (lastSaved.current[body.session_id] === serialised)
      return saveQueue.current.catch(() => {});
    setSaveState("Saving…");
    saveQueue.current = saveQueue.current
      .catch(() => {})
      .then(() => api("/session/update", body))
      .then((r) => {
        lastSaved.current[body.session_id] = serialised;
        setSessions(r.sessions);
        if (snapshot.current?.session_id === body.session_id)
          setSaveState("Saved on this computer");
      })
      .catch((e) => {
        setSaveState("Could not save — try again");
        throw e;
      });
    return saveQueue.current;
  }
  useEffect(() => {
    if (!session) return;
    setSaveState("Saving…");
    const timer = setTimeout(
      () => persist().catch((e) => setError(e.message)),
      450,
    );
    return () => clearTimeout(timer);
  }, [snapshotJSON]);
  useEffect(() => {
    const saveBeforeLeaving = () => {
      if (!snapshot.current) return;
      fetch("/api/session/update", {
        method: "POST",
        keepalive: true,
        headers: {
          "Content-Type": "application/json",
          "X-Data-Explorer": "local-interface",
        },
        body: JSON.stringify(snapshot.current),
      }).catch(() => {});
    };
    window.addEventListener("pagehide", saveBeforeLeaving);
    return () => window.removeEventListener("pagehide", saveBeforeLeaving);
  }, []);

  function hydrate(data) {
    const w = data.workspace || {};
    const id = data.datasets.some((d) => d.profile.dataset_id === w.activeId)
      ? w.activeId
      : data.datasets[0]?.profile.dataset_id || null;
    const valid = w.plan?.dataset_id === id;
    setSession(data);
    setActiveId(id);
    setScope(
      w.scope === "session" ||
        data.datasets.some((d) => d.profile.dataset_id === w.scope)
        ? w.scope
        : "session",
    );
    setMode(
      w.navigationVersion === 2 && w.mode === "advanced"
        ? "advanced"
        : "simple",
    );
    setView(
      w.navigationVersion === 2 &&
        ["overview", "chat", "files"].includes(w.view)
        ? w.view
        : "overview",
    );
    setOverviewState(w.overview || { mode: "simple" });
    setChatContext(
      w.chatContext &&
        data.datasets.some(
          (d) => d.profile.dataset_id === w.chatContext.dataset_id,
        )
        ? w.chatContext
        : null,
    );
    setChatFinding(w.chatFinding || null);
    setPlan(valid ? w.plan : null);
    setRequest(valid ? w.request || "" : "");
    setAutoTitle(w.autoTitle !== false);
    setDraft(valid || w.draft?.failed ? w.draft || null : null);
    setInput(w.input || "");
    setClarification(w.clarification || null);
    setRun(null);
    setPreview(null);
    setPrepareError("");
    setCombine(false);
    setError("");
    if (w.runId && data.run_ids.includes(w.runId))
      api(`/sessions/${data.id}/runs/${w.runId}`)
        .then(setRun)
        .catch((e) => setError(e.message));
    window.scrollTo({ top: 0 });
  }
  async function action(fn) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const refreshList = async () => setSessions(await api("/sessions"));
  const openSession = (id) =>
    action(async () => {
      await persist();
      hydrate(await api(`/sessions/${id}`));
    });
  const createSession = () =>
    action(async () => {
      await persist();
      hydrate(await api("/session/create", {}));
      await refreshList();
    });
  const goHome = () =>
    action(async () => {
      await persist();
      setSession(null);
      setPreview(null);
      setDraft(null);
      setPlan(null);
    });

  // A preview always belongs to one exact session, file, request and plan.
  const wantsPreview =
    view === "chat" &&
    session &&
    dataset &&
    plan &&
    (mode === "advanced" || (draft && !draft.failed));
  useEffect(() => {
    setPreview(null);
    setPrepareError("");
    if (!wantsPreview) {
      setPreparing(false);
      return;
    }
    const controller = new AbortController();
    setPreparing(true);
    const timer = setTimeout(
      () =>
        api(
          "/prepare",
          {
            session_id: session.id,
            dataset_id: activeId,
            plan,
            request: sentRequest,
            conversation_id: draft?.conversationId,
          },
          controller.signal,
        )
          .then(setPreview)
          .catch((e) => {
            if (e.name !== "AbortError") setPrepareError(e.message);
          })
          .finally(() => {
            if (!controller.signal.aborted) setPreparing(false);
          }),
      200,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [
    wantsPreview,
    session?.id,
    dataset,
    activeId,
    plan,
    sentRequest,
    nonce,
    draft?.conversationId,
  ]);

  const scrollToEnd = () =>
    setTimeout(
      () =>
        document
          .querySelector(".composer-dock")
          ?.scrollIntoView({ behavior: "smooth", block: "end" }),
      80,
    );
  const loadRunPayload = useCallback(
    (id) =>
      api(`/sessions/${session.id}/runs/${id}`)
        .then((p) => setCache((c) => ({ ...c, [id]: p })))
        .catch((e) => setError(e.message)),
    [session?.id],
  );
  function resetWork() {
    setPlan(null);
    setRequest("");
    setDraft(null);
    setRun(null);
    setPreview(null);
    setClarification(null);
  }
  function selectSource(id) {
    setChatContext(null);
    setChatFinding(null);
    setActiveId(id);
    resetWork();
    if (mode === "advanced") {
      const s = datasets.find((d) => d.profile.dataset_id === id)
        ?.suggestions[0];
      if (s) {
        setPlan(structuredClone(s.plan));
        setRequest(s.title);
        setAutoTitle(true);
      }
    }
  }
  function startDraft({
    request: words,
    plan: next,
    notes = [],
    manual = false,
    generated = false,
    conversationId = null,
  }) {
    if (chatContext && next.dataset_id !== chatContext.dataset_id)
      setChatContext(null);
    setActiveId(next.dataset_id);
    setError("");
    setClarification(null);
    setView("chat");
    setPlan(structuredClone(next));
    setRequest(words);
    setAutoTitle(generated);
    setDraft({
      key: Date.now(),
      request: words,
      notes,
      manual,
      conversationId,
      original: structuredClone(next),
    });
    scrollToEnd();
  }
  function chooseSuggestion(item) {
    if (chatContext?.dataset_id === item.plan.dataset_id) {
      item = {
        ...item,
        plan: {
          ...item.plan,
          filters: [
            ...chatContext.filters,
            ...item.plan.filters.filter(
              (f) =>
                !chatContext.filters.some(
                  (old) => JSON.stringify(old) === JSON.stringify(f),
                ),
            ),
          ],
        },
      };
    }
    if (mode === "advanced") {
      setActiveId(item.plan.dataset_id);
      setPlan(structuredClone(item.plan));
      setRequest(item.title);
      setAutoTitle(true);
      setRun(null);
    } else
      startDraft({ request: item.title, plan: item.plan, generated: true });
  }
  function changePlan(next) {
    setPlan(next);
    if (
      autoTitle ||
      (draft?.original &&
        JSON.stringify(next) !== JSON.stringify(draft.original))
    ) {
      setRequest(planTitle(next, dataset.profile.columns));
      setAutoTitle(true);
    }
  }
  function askWith(words, id) {
    return action(async () => {
      setPendingQuestion(words);
      try {
        await persist();
        const answer = await api("/session/question", {
          session_id: session.id,
          request: words,
          ...(id ? { dataset_id: id } : {}),
          ...(chatContext && (!id || id === chatContext.dataset_id)
            ? { context_plan: chatContext }
            : {}),
          ...(focusedFinding && id === chatFinding.datasetId
            ? { finding_id: focusedFinding.id }
            : {}),
        });
        setInput("");
        resetWork();
        if (answer.conversation) {
          setSession((s) => ({ ...s, conversation: answer.conversation }));
          refreshModel();
        }
        if (answer.clarification) {
          resetWork();
          setClarification(answer);
          scrollToEnd();
        } else if (answer.plan)
          startDraft({
            request: words,
            plan: answer.plan,
            notes: answer.notes,
            conversationId: answer.conversation_id,
          });
        else scrollToEnd();
      } catch (e) {
        setError(e.message);
        refreshModel();
      } finally {
        setPendingQuestion("");
      }
    });
  }
  const ask = () =>
    input.trim() && askWith(input.trim(), scope === "session" ? null : scope);
  async function upload(files) {
    const selected = [...(files || [])];
    if (!selected.length) return;
    await action(async () => {
      await persist();
      let current = session;
      if (!current) {
        current = await api("/session/create", {
          title: selected[0].name.replace(/\.csv$/i, ""),
        });
        hydrate(current);
      }
      let added = 0;
      try {
        for (const file of selected) {
          if (!file.name.toLowerCase().endsWith(".csv"))
            throw new Error(
              `${file.name}: choose a CSV file. Export Excel sheets as CSV first.`,
            );
          if (file.size > 5 * 1024 * 1024)
            throw new Error(`${file.name}: choose a CSV no larger than 5 MB.`);
          const bytes = new Uint8Array(await file.arrayBuffer());
          let binary = "";
          for (let i = 0; i < bytes.length; i += 8192)
            binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
          current = await api("/session/upload", {
            session_id: current.id,
            filename: file.name,
            content: btoa(binary),
          });
          added++;
          setSession(current);
          setOverviewState((state) => ({
            ...state,
            findingSourceId: undefined,
          }));
        }
      } catch (e) {
        throw new Error(
          `${e.message}${added ? ` ${added} file(s) were added successfully.` : ""}`,
        );
      } finally {
        if (!activeId && current.datasets.length)
          setActiveId(current.datasets[0].profile.dataset_id);
        setView("overview");
        await refreshList();
      }
    });
  }
  const tryExample = () =>
    action(async () => {
      await persist();
      let p = await api("/session/create", { title: "Explore shop sales" });
      p = await api("/session/example", { session_id: p.id });
      hydrate(p);
      await refreshList();
    });
  const toggleFile = (id, archived) =>
    action(async () => {
      await persist();
      const p = await api("/session/file", {
        session_id: session.id,
        dataset_id: id,
        archived,
      });
      setSession(p);
      setNonce((n) => n + 1);
      if (archived && chatContext?.dataset_id === id) setChatContext(null);
      if (archived && chatFinding?.datasetId === id) setChatFinding(null);
      if (archived && scope === id) setScope("session");
      if (id === activeId && archived) {
        resetWork();
        setActiveId(p.datasets[0]?.profile.dataset_id || null);
      }
      await refreshList();
    });
  const combined = (payload) => {
    setSession(payload.session);
    selectSource(payload.dataset_id);
    if (mode === "advanced") {
      const item = payload.session.datasets.find(
        (d) => d.profile.dataset_id === payload.dataset_id,
      ).suggestions[0];
      setPlan(structuredClone(item.plan));
      setRequest(item.title);
      setAutoTitle(true);
    }
    setScope(payload.dataset_id);
    setCombine(false);
    setView("chat");
    refreshList().catch((e) => setError(e.message));
    if (clarification?.request)
      askWith(clarification.request, payload.dataset_id);
  };
  const confirm = () =>
    action(async () => {
      const result = await api("/confirm", { token: preview.token });
      setCache((c) => ({ ...c, [result.record.run_id]: result }));
      setRun(result);
      setDraft(null);
      setPlan(null);
      setPreview(null);
      setSession((s) => ({
        ...s,
        runs: [...s.runs, result.record],
        run_ids: [...s.run_ids, result.record.run_id],
        conversation: result.conversation || s.conversation,
      }));
      if (mode === "advanced") setPlan(result.plan);
      setNonce((n) => n + 1);
      await refreshList();
      scrollToEnd();
    });
  const replay = (id) =>
    action(async () => {
      const result = await api("/replay", {
        session_id: session.id,
        run_id: id,
      });
      setCache((c) => ({ ...c, [result.record.run_id]: result }));
      setSession((s) => ({
        ...s,
        runs: [...s.runs, result.record],
        run_ids: [...s.run_ids, result.record.run_id],
      }));
      if (mode === "advanced") setRun(result);
      await refreshList();
    });
  function editRun(saved, withResult = false) {
    setChatContext(null);
    if (!datasets.some((d) => d.profile.dataset_id === saved.plan.dataset_id)) {
      setError(
        "Restore this answer’s file in Files before changing the question.",
      );
      return;
    }
    startDraft({
      request: saved.record.request,
      plan: saved.plan,
      manual: true,
    });
    if (withResult) setRun(saved);
  }
  const openInAdvanced = (id, result) =>
    action(async () => {
      const saved =
        cache[id] || (await api(`/sessions/${session.id}/runs/${id}`));
      editRun(saved, result);
    });
  function switchMode(next) {
    setMode(next);
    setView("chat");
    if (next === "advanced" && !plan && dataset) {
      const s = dataset.suggestions[0];
      setPlan(structuredClone(s.plan));
      setRequest(s.title);
      setAutoTitle(true);
    } else if (next === "simple" && plan && !draft && !run)
      setDraft({
        key: Date.now(),
        request: sentRequest,
        manual: true,
        original: plan,
      });
  }
  function askFromOverview(source, selectedPlan, finding, question) {
    resetWork();
    setRun(null);
    setMode("simple");
    setActiveId(source.profile.dataset_id);
    setScope(source.profile.dataset_id);
    setChatContext(selectedPlan ? structuredClone(selectedPlan) : null);
    setChatFinding(
      finding ? { datasetId: source.profile.dataset_id, id: finding.id } : null,
    );
    setInput(finding ? question || "Can you explain this finding?" : "");
    setView("chat");
    window.scrollTo({ top: 0 });
  }
  const pick = () => fileInput.current.click();

  return (
    <div
      className="app"
      onDragOver={(e) => {
        if ([...e.dataTransfer.types].includes("Files")) {
          e.preventDefault();
          setDragging(true);
        }
      }}
      onDragLeave={(e) => {
        if (!e.relatedTarget) setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        upload(e.dataTransfer.files);
      }}
    >
      {dragging && (
        <div className="drop-overlay">
          <IconFolder size={44} />
          <strong>
            Drop CSV files into {session ? "this session" : "a new session"}
          </strong>
          <span>They stay on this computer.</span>
        </div>
      )}
      <input
        ref={fileInput}
        type="file"
        multiple
        accept=".csv,text/csv"
        className="visually-hidden"
        aria-label="Choose CSV files"
        onChange={(e) => {
          upload(e.target.files);
          e.target.value = "";
        }}
      />
      <aside className="sidebar">
        <div className="brand-row">
          <button className="brand" onClick={goHome} disabled={busy}>
            <Logo />
            SheetChat
          </button>
          <button
            className="icon-button theme-toggle"
            aria-label={
              theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
            }
            onClick={() => chooseTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <IconSun size={19} /> : <IconMoon size={19} />}
          </button>
        </div>
        <button
          className="button secondary new-file"
          onClick={createSession}
          disabled={busy}
        >
          <IconPlus size={18} />
          New session
        </button>
        <nav className="file-list" aria-label="Your sessions">
          <span className="recent-label">Your sessions</span>
          {sessions.map((s) => (
            <button
              key={s.id}
              aria-current={s.id === session?.id ? "page" : undefined}
              onClick={() => openSession(s.id)}
              disabled={busy}
            >
              <IconFolder size={18} />
              <span>
                <strong title={s.title}>{s.title}</strong>
                <small>
                  {s.file_count} {s.file_count === 1 ? "file" : "files"} ·{" "}
                  {s.answer_count} {s.answer_count === 1 ? "answer" : "answers"}
                </small>
              </span>
            </button>
          ))}
          {loaded && !sessions.length && (
            <p className="hint">Your projects will appear here.</p>
          )}
        </nav>
        <div className="privacy">
          <button
            onClick={() => setPrivacyOpen(!privacyOpen)}
            aria-expanded={privacyOpen}
          >
            <IconLock size={16} />
            <span>
              Stays on this computer
              <small>
                {modelStatus?.connected
                  ? `Local AI ready · ${modelStatus.model}`
                  : "Local AI disconnected"}
              </small>
            </span>
          </button>
          {privacyOpen && (
            <p>
              Your CSVs, sessions, questions and answers are saved here. The AI
              runs through Ollama on this computer. Your data is not sent to a
              cloud AI.
              <button className="link" onClick={refreshModel}>
                Check connection
              </button>
            </p>
          )}
        </div>
      </aside>
      <div className="main">
        {error && (
          <div className="page-error">
            <Dismissable message={error} onClose={() => setError("")} />
          </div>
        )}
        {!loaded && (
          <p className="loading" role="status">
            Opening SheetChat…
          </p>
        )}
        {loaded && !session && (
          <SessionWelcome
            busy={busy}
            onCreate={createSession}
            onPick={pick}
            onExample={tryExample}
            sessions={sessions}
            onOpen={openSession}
          />
        )}
        {session && (
          <>
            <header className="file-header session-header">
              <div className="file-title">
                <IconFolder size={22} />
                <div>
                  <label className="session-name">
                    <span className="visually-hidden">Session name</span>
                    <input
                      aria-label="Session name"
                      disabled={busy}
                      value={session.title}
                      maxLength={100}
                      onChange={(e) =>
                        setSession((s) => ({ ...s, title: e.target.value }))
                      }
                    />
                    <IconPencil size={13} />
                  </label>
                  <small role="status">{saveState}</small>
                </div>
              </div>
            </header>
            <nav className="session-tabs" aria-label="Session pages">
              {[
                ["overview", "Overview"],
                ["chat", "Conversation"],
                [
                  "files",
                  `Files (${datasets.filter((d) => !d.origin).length})`,
                ],
              ].map(([id, title]) => (
                <button
                  key={id}
                  aria-current={view === id ? "page" : undefined}
                  onClick={() => setView(id)}
                  disabled={busy}
                >
                  {title}
                </button>
              ))}
              <button
                className="button secondary small add-files"
                onClick={pick}
                disabled={busy}
              >
                <IconPlus size={16} />
                Add CSVs
              </button>
            </nav>
            {combine && (
              <div className="session-content">
                <CombineFiles
                  key={session.id}
                  session={session}
                  busy={busy}
                  onBefore={persist}
                  onBusy={setBusy}
                  onDone={combined}
                  onClose={() => setCombine(false)}
                />
              </div>
            )}
            {view === "files" && (
              <SessionFiles
                session={session}
                busy={busy}
                onPick={pick}
                onChoose={(id) => {
                  selectSource(id);
                  setScope(id);
                  setView("chat");
                }}
                onToggle={toggleFile}
                onCombine={() => setCombine(true)}
              />
            )}
            {view === "overview" && (
              <Overview
                session={session}
                state={overviewState}
                onChange={setOverviewState}
                onGoal={(goal) => setSession((s) => ({ ...s, goal }))}
                onPick={pick}
                onFiles={() => setView("files")}
                onCombine={() => setCombine(true)}
                onAsk={askFromOverview}
                busy={busy}
                modelReady={modelStatus?.connected}
              />
            )}
            {view === "chat" && (
              <>
                <div className="conversation-heading">
                  <div>
                    <h1>Conversation</h1>
                    <p className="hint">
                      Ask a question about this session. You check each
                      calculation before it is saved.
                    </p>
                  </div>
                  <button
                    className="button secondary small"
                    disabled={busy}
                    onClick={() =>
                      switchMode(mode === "simple" ? "advanced" : "simple")
                    }
                  >
                    {mode === "simple"
                      ? "Calculation controls"
                      : "Back to conversation"}
                  </button>
                </div>
                {focusedFinding && (
                  <div className="chat-context">
                    <strong>Finding from Overview</strong>
                    <p>
                      {findingSource.origin?.filenames.join(" + ") ||
                        findingSource.profile.filename}
                      {" · Average "}
                      {focusedFinding.measure}
                      {focusedFinding.id === "time"
                        ? " over time"
                        : ` by ${focusedFinding.dimension}`}
                    </p>
                    <button
                      className="link"
                      disabled={busy}
                      onClick={() => setChatFinding(null)}
                    >
                      Clear finding
                    </button>
                  </div>
                )}
                {chatContext && (
                  <div className="chat-context">
                    <strong>Selection from Overview</strong>
                    <p>
                      {
                        datasets.find(
                          (d) =>
                            d.profile.dataset_id === chatContext.dataset_id,
                        )?.profile.filename
                      }{" "}
                      ·{" "}
                      {describePlan(
                        chatContext,
                        datasets.find(
                          (d) =>
                            d.profile.dataset_id === chatContext.dataset_id,
                        )?.profile.columns || [],
                      )}
                    </p>
                    <div className="reply-actions">
                      <button
                        className="button secondary small"
                        disabled={busy || !!draft}
                        onClick={() =>
                          startDraft({
                            request: planTitle(
                              chatContext,
                              dataset.profile.columns,
                            ),
                            plan: chatContext,
                            generated: true,
                          })
                        }
                      >
                        Review this calculation
                      </button>
                      <button
                        className="link"
                        onClick={() => setChatContext(null)}
                      >
                        Clear selection
                      </button>
                    </div>
                    <small>
                      Your next question keeps these row conditions.
                    </small>
                  </div>
                )}
                {mode === "simple" ? (
                  <main className="chat conversation-chat">
                    <div className="thread">
                      {timeline.map(({ key, record: r, exchange }) => (
                        <div key={key}>
                          {exchange && (
                            <ChatExchange
                              exchange={exchange}
                              busy={busy}
                              onReview={() =>
                                startDraft({
                                  request: exchange.request,
                                  plan: exchange.plan,
                                  conversationId: exchange.id,
                                })
                              }
                            />
                          )}
                          {r && (
                            <ThreadItem
                              hideQuestion={!!exchange}
                              record={r}
                              cache={cache}
                              load={loadRunPayload}
                              columns={cache[r.run_id]?.source_columns || []}
                              busy={busy}
                              onReplay={replay}
                              onEdit={editRun}
                              onNext={(next) =>
                                startDraft({
                                  request: planTitle(
                                    next,
                                    cache[r.run_id]?.source_columns || [],
                                  ),
                                  plan: next,
                                  generated: true,
                                })
                              }
                              sessionId={session.id}
                            />
                          )}
                        </div>
                      ))}
                      {pendingQuestion && (
                        <div className="thread-item" role="status">
                          <div className="bubble-row">
                            <p className="bubble">{pendingQuestion}</p>
                          </div>
                          <p className="hint">Local AI is replying…</p>
                        </div>
                      )}
                      {clarification && (
                        <section className="card reply">
                          <p className="bubble">{clarification.request}</p>
                          <h3>{clarification.clarification}</h3>
                          <p className="hint">
                            I’ll only use the files you choose.
                          </p>
                          <div className="reply-actions">
                            {clarification.choices.map((c) => (
                              <button
                                className="button secondary small"
                                key={c.id}
                                disabled={busy}
                                onClick={() =>
                                  askWith(clarification.request, c.id)
                                }
                              >
                                {c.title}
                              </button>
                            ))}
                            <button
                              className="button primary small"
                              onClick={() => setCombine(true)}
                            >
                              Use files together…
                            </button>
                            <button
                              className="button ghost small"
                              onClick={() => setClarification(null)}
                            >
                              Cancel
                            </button>
                          </div>
                        </section>
                      )}
                      {draft && dataset && (
                        <div>
                          <p className="source-note">
                            Using:{" "}
                            {dataset.origin
                              ? dataset.origin.filenames.join(" + ")
                              : dataset.profile.filename}
                          </p>
                          {dataset.origin && (
                            <p className="hint">{dataset.origin.explanation}</p>
                          )}
                          <DraftCard
                            key={draft.key}
                            dataset={dataset}
                            draft={draft}
                            plan={plan}
                            changePlan={changePlan}
                            preview={preview}
                            preparing={preparing}
                            prepareError={prepareError}
                            busy={busy}
                            onConfirm={confirm}
                            onCancel={resetWork}
                            onSetUpMyself={() =>
                              startDraft({
                                request: draft.request,
                                plan:
                                  chatContext?.dataset_id ===
                                  dataset.profile.dataset_id
                                    ? chatContext
                                    : dataset.suggestions[0].plan,
                                manual: true,
                              })
                            }
                          />
                        </div>
                      )}
                    </div>
                    <div className="composer-dock">
                      {!draft && !clarification && datasets.length > 0 && (
                        <div className="session-suggestions">
                          <p className="chips-label">A place to start</p>
                          <div className="suggestion-grid">
                            {datasets
                              .filter(
                                (d) =>
                                  scope === "session" ||
                                  scope === d.profile.dataset_id,
                              )
                              .slice(0, 4)
                              .flatMap((d) =>
                                d.suggestions
                                  .slice(0, thread.length ? 1 : 2)
                                  .map((s) => (
                                    <button
                                      key={d.profile.dataset_id + s.title}
                                      className="suggestion-card"
                                      disabled={busy}
                                      onClick={() => chooseSuggestion(s)}
                                    >
                                      <strong>{s.title}</strong>
                                      <small>
                                        {d.profile.filename} · {s.detail}
                                      </small>
                                    </button>
                                  )),
                              )}
                          </div>
                        </div>
                      )}
                      {datasets.length > 0 && (
                        <label className="question-scope">
                          Ask about
                          <select
                            aria-label="Files for this question"
                            disabled={busy}
                            value={scope}
                            onChange={(e) => {
                              setScope(e.target.value);
                              if (e.target.value !== chatContext?.dataset_id)
                                setChatContext(null);
                              if (e.target.value !== chatFinding?.datasetId)
                                setChatFinding(null);
                            }}
                          >
                            <option value="session">The whole session</option>
                            {datasets.map((d) => (
                              <option
                                key={d.profile.dataset_id}
                                value={d.profile.dataset_id}
                              >
                                {d.profile.filename}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      <Composer
                        filename={session.title}
                        value={input}
                        setValue={setInput}
                        onSend={ask}
                        busy={busy}
                        modelStatus={modelStatus}
                        thinking={!!pendingQuestion}
                        disabled={!!clarification}
                      />
                    </div>
                  </main>
                ) : (
                  <main className="advanced-session">
                    {datasets.length > 0 && (
                      <label className="field source-picker">
                        <span className="field-label">
                          Files used by this calculation
                        </span>
                        <select
                          aria-label="Advanced source"
                          disabled={busy}
                          value={activeId || ""}
                          onChange={(e) => selectSource(e.target.value)}
                        >
                          {datasets.map((d) => (
                            <option
                              key={d.profile.dataset_id}
                              value={d.profile.dataset_id}
                            >
                              {d.profile.filename}
                              {d.origin
                                ? ` (${d.origin.filenames.join(" + ")})`
                                : ""}
                            </option>
                          ))}
                        </select>
                        <span className="hint">
                          Combine files in Files to calculate across them.
                        </span>
                      </label>
                    )}
                    {dataset && plan && (
                      <AdvancedView
                        dataset={dataset}
                        plan={plan}
                        request={request}
                        onRename={(v) => {
                          setRequest(v);
                          setAutoTitle(false);
                        }}
                        changePlan={changePlan}
                        onStartFrom={chooseSuggestion}
                        preview={preview}
                        preparing={preparing}
                        prepareError={prepareError}
                        busy={busy}
                        run={run}
                        onRun={confirm}
                        onReplay={() => run && replay(run.record.run_id)}
                      />
                    )}
                    <div className="adv-history">
                      <HistoryView
                        runs={[...thread].reverse()}
                        advanced
                        busy={busy}
                        onOpen={(id) => openInAdvanced(id, true)}
                        onDuplicate={(id) => openInAdvanced(id, false)}
                        onHome={() => switchMode("simple")}
                        setError={setError}
                      />
                    </div>
                  </main>
                )}
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
