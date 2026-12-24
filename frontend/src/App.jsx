import { useState, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import {
  RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, Radar, Legend,
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid,
} from "recharts";
import "./App.css";
import RoleExplorer from "./RoleExplorer";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const TOKEN_KEY = "sb_token";
const EMAIL_KEY = "sb_email";

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY) || "");
  const [email, setEmail] = useState(() => localStorage.getItem(EMAIL_KEY) || "");
  const [showAuth, setShowAuth] = useState(false);
  const [authMode, setAuthMode] = useState("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [authBusy, setAuthBusy] = useState(false);

  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [fileKey, setFileKey] = useState(0);
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [roadmaps, setRoadmaps] = useState({});

  // fetch wrapper that adds the login token and logs out when it has expired
  async function request(path, options = {}, tk = token) {
    const headers = { ...(options.headers || {}) };
    if (tk) headers.Authorization = `Bearer ${tk}`;
    const res = await fetch(`${API}${path}`, { ...options, headers });
    if (res.status === 401 && tk && !path.startsWith("/auth/")) {
      logout();
      throw new Error("Your session expired. Please log in again.");
    }
    return res;
  }

  function logout() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EMAIL_KEY);
    setToken("");
    setEmail("");
    setHistory([]);
    setRoadmaps({});
    setResult((r) => (r ? { ...r, logged_in: false, learned_skills: [] } : r));
  }

  async function loadHistory(tk = token) {
    if (!tk) return;
    try {
      const res = await request("/progress", {}, tk);
      if (res.ok) setHistory((await res.json()).history);
    } catch (e) {
      /* ignore */
    }
  }

  useEffect(() => {
    loadHistory();
  }, []);

  async function runText(content, tk = token) {
    const res = await request(
      "/analyze/text",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: content }) },
      tk
    );
    if (!res.ok) throw new Error("Server error");
    return res.json();
  }

  async function submitAuth() {
    setAuthError("");
    setAuthBusy(true);
    try {
      const res = await request(
        `/auth/${authMode}`,
        { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: authEmail, password: authPassword }) },
        ""
      );
      const data = await res.json();
      if (!res.ok) {
        setAuthError(typeof data.detail === "string" ? data.detail : "Something went wrong.");
        return;
      }
      localStorage.setItem(TOKEN_KEY, data.token);
      localStorage.setItem(EMAIL_KEY, data.email);
      setToken(data.token);
      setEmail(data.email);
      setShowAuth(false);
      setAuthPassword("");
      setError("");
      loadHistory(data.token);
      if (result) setResult(await runText(result.source_text, data.token)); // pick up saved progress
    } catch (e) {
      setAuthError("Could not reach the server. Is the backend running?");
    } finally {
      setAuthBusy(false);
    }
  }

  async function deleteAccount() {
    if (!window.confirm("Delete your account and all saved progress? This cannot be undone.")) return;
    try {
      await request("/auth/me", { method: "DELETE" });
      logout();
    } catch (e) {
      setError("Could not delete the account.");
    }
  }
    function clearFile() {
    setFile(null);
    setFileKey((k) => k + 1);
  }

  async function analyze() {
    if (!file && !text.trim()) {
      setError("Paste your skills or upload a PDF resume first.");
      return;
    }
    setLoading(true);
    setError("");
    setResult(null);
    setRoadmaps({});
    try {
      let data;
      if (file) {
        const form = new FormData();
        form.append("file", file);
        const res = await request("/analyze/resume", { method: "POST", body: form });
        if (!res.ok) throw new Error("Server error");
        data = await res.json();
      } else {
        data = await runText(text);
      }
      setResult(data);
      loadHistory();
    } catch (e) {
      setError(e.message.includes("session") ? e.message : "Could not reach the backend. Is it running?");
    } finally {
      setLoading(false);
    }
  }

  async function toggleLearned(skill) {
    if (!token) {
      setError("Log in to track the skills you have learned.");
      setShowAuth(true);
      return;
    }
    try {
      await request("/progress/toggle", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ skill }),
      });
      setResult(await runText(result.source_text));
      setRoadmaps({});
      setError("");
      loadHistory();
    } catch (e) {
      setError(e.message || "Could not update progress.");
    }
  }

  async function getRoadmap(job) {
    setRoadmaps((r) => ({ ...r, [job.job_id]: { loading: true } }));
    try {
      const res = await request("/ai/roadmap", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          job_title: job.title,
          have: job.skills.filter((s) => s.status === "have").map((s) => s.name),
          missing: [...job.missing_core, ...job.missing_nice],
          weeks: 4,
        }),
      });
      if (!res.ok) throw new Error("AI error");
      const data = await res.json();
      setRoadmaps((r) => ({ ...r, [job.job_id]: { text: data.roadmap } }));
    } catch (e) {
      setRoadmaps((r) => ({ ...r, [job.job_id]: { error: "Could not generate roadmap." } }));
    }
  }

  const top = result?.top_matches?.[0];
  const radarData = top
    ? top.skills.map((s) => ({
        skill: s.name,
        You: s.status === "have" ? 100 : s.status === "related" ? 50 : 0,
        Required: 100,
      }))
    : [];

  const progressData = history.map((h, i) => ({
    run: i + 1,
    score: h.top_score,
    label: `${h.top_job} (${h.created_at.slice(5, 16).replace("T", " ")})`,
  }));

  return (
    <div className="container">
      <div className="topbar">
        <div>
          <h1>SkillBridge AI</h1>
          <p className="subtitle">Career gap analysis, job matching and progress tracking</p>
        </div>
        <div className="account">
          {token ? (
            <>
              <span className="who">{email}</span>
              <button className="secondary" onClick={logout}>Log out</button>
            </>
          ) : (
            <button onClick={() => { setShowAuth((v) => !v); setAuthError(""); }}>Log in / Sign up</button>
          )}
        </div>
      </div>

      {!token && !showAuth && (
        <p className="banner">
          You are using SkillBridge as a guest. Log in to save your progress and track learned skills.
        </p>
      )}

      {showAuth && !token && (
        <div className="card">
          <div className="tabs">
            <button className={authMode === "login" ? "tab active" : "tab"} onClick={() => { setAuthMode("login"); setAuthError(""); }}>
              Log in
            </button>
            <button className={authMode === "register" ? "tab active" : "tab"} onClick={() => { setAuthMode("register"); setAuthError(""); }}>
              Create account
            </button>
          </div>
          <div className="auth-form">
            <input
              type="email"
              placeholder="Email"
              value={authEmail}
              onChange={(e) => setAuthEmail(e.target.value)}
              autoComplete="email"
            />
            <input
              type="password"
              placeholder="Password (8+ characters)"
              value={authPassword}
              onChange={(e) => setAuthPassword(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submitAuth()}
              autoComplete={authMode === "login" ? "current-password" : "new-password"}
            />
            <button onClick={submitAuth} disabled={authBusy}>
              {authBusy ? "Please wait..." : authMode === "login" ? "Log in" : "Create account"}
            </button>
          </div>
          {authError && <p className="error">{authError}</p>}
        </div>
      )}

      <div className="card">
        <textarea
          rows={5}
          placeholder="Paste your resume text or list your skills (e.g. Python, SQL, Git, React)..."
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="row">
                    <div className="file-group">
            <label className="file">
              Or upload PDF resume:
              <input
                key={fileKey}
                type="file"
                accept=".pdf"
                onChange={(e) => setFile(e.target.files[0] || null)}
              />
            </label>
            {file && (
              <button className="secondary small" onClick={clearFile}>
                ✕ Remove file
              </button>
            )}
          </div>
          <button onClick={analyze} disabled={loading}>
            {loading ? "Analyzing..." : "Analyze"}
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </div>
            <RoleExplorer api={API} sourceText={result?.source_text || ""} />
      {result && (
        <>
          <div className="card">
            <h2>Your skills</h2>
            <div className="tags">
              {result.detected_skills.length === 0 && <span>No skills detected</span>}
              {result.detected_skills.map((s) => (
                <span key={s} className="tag green">{s}</span>
              ))}
              {result.learned_skills.map((s) => (
                <span key={s} className="tag purple chip" title="Click to undo" onClick={() => toggleLearned(s)}>
                  ✓ {s} (learned)
                </span>
              ))}
            </div>
          </div>

          {result.resume && (
            <div className="card">
              <div className="job-header">
                <h2 style={{ margin: 0 }}>Resume score</h2>
                <strong className="big">{result.resume.score}/100</strong>
              </div>
              <div className="bar">
                <div className="fill" style={{ width: `${result.resume.score}%` }} />
              </div>
              <div className="checks">
                {result.resume.checks.map((c) => (
                  <span key={c.label} className={`check ${c.ok ? "ok" : "bad"}`}>
                    {c.ok ? "✓" : "✗"} {c.label}
                  </span>
                ))}
              </div>
              {result.resume.tips.length > 0 && (
                <>
                  <p className="label">How to improve:</p>
                  <ul className="tips">
                    {result.resume.tips.map((t) => (
                      <li key={t}>{t}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          )}

          {top && (
            <div className="card">
              <h2>Skill gap: {top.title}</h2>
              <p className="label">Outer edge = job requirement. Purple = what you cover (half = related skill).</p>
              <ResponsiveContainer width="100%" height={340}>
                <RadarChart data={radarData} outerRadius="70%">
                  <PolarGrid />
                  <PolarAngleAxis dataKey="skill" tick={{ fontSize: 12 }} />
                  <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                  <Radar name="Required" dataKey="Required" stroke="#9ca3af" fill="#9ca3af" fillOpacity={0.12} />
                  <Radar name="You" dataKey="You" stroke="#7c3aed" fill="#7c3aed" fillOpacity={0.45} />
                  <Legend />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          )}

          <h2>Top job matches</h2>
          {result.top_matches.map((job) => {
            const rm = roadmaps[job.job_id];
            const hasMissing = job.missing_core.length + job.missing_nice.length > 0;
            return (
              <div className="card" key={job.job_id}>
                <div className="job-header">
                  <h3>{job.title}</h3>
                  <strong>{job.match_percent}%</strong>
                </div>
                <div className="bar">
                  <div className="fill" style={{ width: `${job.match_percent}%` }} />
                </div>
                <p className="label">
                  Skill fit {job.skill_percent}% · Text similarity {job.context_percent}%
                  {job.postings ? ` · Based on ${job.postings} real job postings` : ""}
                </p>

                <div className="tags">
                  {job.skills.map((s) => {
                    if (s.status === "have")
                      return (
                        <span key={s.name} className="tag green">
                          {s.name}{s.type === "core" ? " ★" : ""}
                        </span>
                      );
                    const cls = s.status === "related" ? "yellow" : "red";
                    return (
                      <span
                        key={s.name}
                        className={`tag ${cls} chip`}
                        title="Click if you have learned this skill"
                        onClick={() => toggleLearned(s.name)}
                      >
                        {s.status === "related" ? "~ " : ""}{s.name}{s.type === "core" ? " ★" : ""}
                      </span>
                    );
                  })}
                </div>
                <p className="legend">
                  ★ core skill · green = you have it · yellow = related skill gives half credit · red = missing
                  (log in, then click a red or yellow skill when you've learned it)
                </p>

                {job.related.length > 0 && (
                  <p className="label">
                    {job.related.map((r) => `${r.have} partly covers ${r.need}`).join(" · ")}
                  </p>
                )}

                {hasMissing && (
                  <button className="ai-btn" onClick={() => getRoadmap(job)} disabled={rm?.loading}>
                    {rm?.loading ? "Generating..." : "✨ Generate AI roadmap"}
                  </button>
                )}
                {rm?.error && <p className="error">{rm.error}</p>}
                {rm?.text && (
                  <div className="roadmap">
                    <ReactMarkdown>{rm.text}</ReactMarkdown>
                  </div>
                )}
              </div>
            );
          })}

          <div className="card">
            <h2>Learn these first</h2>
            <div className="tags">
              {result.learn_first.map((s) => (
                <span key={s} className="tag blue">{s}</span>
              ))}
            </div>
          </div>
        </>
      )}

      {token && progressData.length > 1 && (
        <div className="card">
          <h2>Your progress over time</h2>
          <p className="label">Best-match score after each analysis. It rises as you mark skills as learned.</p>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={progressData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="run" label={{ value: "analysis #", position: "insideBottom", offset: -2 }} />
              <YAxis domain={[0, 100]} />
              <Tooltip formatter={(v) => `${v}%`} labelFormatter={(l) => progressData[l - 1]?.label} />
              <Line type="monotone" dataKey="score" stroke="#4f46e5" strokeWidth={2} dot />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {token && (
        <p className="footer-note">
          <button className="link-btn" onClick={deleteAccount}>Delete my account and data</button>
        </p>
      )}
            <p className="attribution">
        Job role data: <a href="https://www.onetcenter.org/database.html" target="_blank" rel="noreferrer">O*NET 31.1 Database</a> by
        the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), used under the{" "}
        <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a> license.
        O*NET® is a trademark of USDOL/ETA. SkillBridge AI has summarized and filtered this information;
        USDOL/ETA has not approved, endorsed, or tested these modifications.
      </p>
    </div>
    
  );
}