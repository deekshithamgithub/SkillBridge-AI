import { useState, useEffect } from "react";

export default function RoleExplorer({ api, sourceText }) {
  const [query, setQuery] = useState("");
  const [suggestions, setSuggestions] = useState([]);
  const [searching, setSearching] = useState(false);
  const [role, setRole] = useState(null);
  const [compare, setCompare] = useState(null);
  const [recs, setRecs] = useState(null); 
  const [aiBusy, setAiBusy] = useState(false);
  const [ticked, setTicked] = useState({});
  const [error, setError] = useState("");

  // search as you type (waits 250 ms after the last key press)
  useEffect(() => {
    const q = query.trim();
    if (q.length < 2 || (role && q === role.title)) {
      setSuggestions([]);
      return;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await fetch(`${api}/roles/search?q=${encodeURIComponent(q)}&limit=6`);
        const data = await res.json();
        if (cancelled) return;
        if (!res.ok) {
          setError(data.detail || "Search failed.");
          setSuggestions([]);
        } else {
          setError("");
          setSuggestions(data.results);
        }
      } catch (e) {
        if (!cancelled) setError("Could not reach the backend.");
      } finally {
        if (!cancelled) setSearching(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, api, role]);

  async function selectRole(code) {
    setSuggestions([]);
    setCompare(null);
    setTicked({});
    try {
      const res = await fetch(`${api}/roles/${encodeURIComponent(code)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not load the role.");
      setRole(data);
      setQuery(data.title);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }  // build a profile with AI for a role that is not in the O*NET database
  async function generateWithAi() {
    const name = query.trim();
    setAiBusy(true);
    setError("");
    setSuggestions([]);
    setCompare(null);
    setTicked({});
    try {
      const res = await fetch(`${api}/roles/ai-profile`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: name }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Could not generate a profile.");
      setRole(data);
      setQuery(data.title);
    } catch (e) {
      setError(e.message);
    } finally {
      setAiBusy(false);
    }
  }

  // compare with the resume whenever a role is chosen and a resume has been analyzed
  useEffect(() => {
    if (!role || !sourceText) {
      setCompare(null);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`${api}/roles/${encodeURIComponent(role.code)}/compare`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: sourceText }),
        });
        if (res.ok && !cancelled) setCompare(await res.json());
      } catch (e) {
        /* ignore */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [role, sourceText, api]);

    // suggest roles from every field that fit the analyzed resume
  useEffect(() => {
    if (!sourceText) {
      setRecs(null);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`${api}/roles/recommend?limit=6`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: sourceText }),
        });
        const data = await res.json();
        if (!cancelled) setRecs(res.ok ? data.results : null);
      } catch (e) {
        if (!cancelled) setRecs(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [sourceText, api]);

  const toggleTick = (id) => setTicked((t) => ({ ...t, [id]: !t[id] }));

  // a plain function (not a component), so the checkboxes keep their state between renders
  const renderBars = (items, prefix) => {
    if (!items.length) return <p className="label">No rated items for this role.</p>;
    return items.map((it) => {
      const id = `${prefix}:${it.name}`;
      return (
        <label className="bar-row" key={id}>
          <input type="checkbox" checked={!!ticked[id]} onChange={() => toggleTick(id)} />
          <span className="bar-name">{it.name}</span>
          <span className="mini-bar">
            <span className="mini-fill" style={{ width: `${it.importance}%` }} />
          </span>
          <span className="bar-pct">{it.importance}</span>
        </label>
      );
    });
  };

  const tickCount = (items, prefix) => items.filter((i) => ticked[`${prefix}:${i.name}`]).length;
  const statusByName = compare ? Object.fromEntries(compare.software.map((s) => [s.name, s.status])) : {};

  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>🔎 Explore any job role</h2>
      <p className="label" style={{ marginTop: 0 }}>
        Type any job title from any field, like “staff nurse”, “chartered accountant”, “graphic designer” or
        “electrician”, and see the skills, knowledge and tools it needs.
      </p>

      <div className="role-search">
        <input
          type="text"
          placeholder="e.g. nurse, civil engineer, teacher, data scientist..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {searching && <span className="searching">searching…</span>}
        {suggestions.length > 0 && (
          <ul className="suggest">
            {suggestions.map((s) => (
              <li key={s.code} onClick={() => selectRole(s.code)}>
                <strong>{s.title}</strong>
                {s.matched_title && s.matched_title.toLowerCase() !== s.title.toLowerCase() && (
                  <span className="also"> · also called “{s.matched_title}”</span>
                )}
              </li>
            ))}
            <li className="ai-item" onClick={generateWithAi}>
              ✨ Not listed? Generate a profile with AI for “{query.trim()}”
            </li>
          </ul>
        )}
      </div>
      {/* {error && <p className="error">{error}</p>}
      {!error && query.trim().length >= 2 && !searching && suggestions.length === 0 && !role && (
        <p className="label">No matching role yet. Try a simpler or more common title.</p>
      )} */}
            {aiBusy && <p className="label">✨ Generating a profile with AI… this can take a few seconds.</p>}
      {!aiBusy && query.trim().length >= 2 && !searching && suggestions.length === 0 && !role && (
        <p className="label">
          No matching role in the database.{" "}
          <button className="secondary small" onClick={generateWithAi}>✨ Generate a profile with AI</button>
        </p>
      )}
            {recs && (
        <div className="recs">
          <h4>Roles that fit your resume (all fields)</h4>
          {recs.length === 0 ? (
            <p className="label">
              Your resume does not say enough to suggest roles. Add your job titles, tools and responsibilities.
            </p>
          ) : (
            <>
              {recs.map((r) => (
                <div className="rec" key={r.code} onClick={() => selectRole(r.code)}>
                  <div className="job-header">
                    <strong>{r.title}</strong>
                    <span>{r.fit_percent}%</span>
                  </div>
                  <div className="bar">
                    <div className="fill" style={{ width: `${r.fit_percent}%` }} />
                  </div>
                  <p className="legend">
                    {r.titles_matched.length > 0 && <>Titles in your resume: {r.titles_matched.join(", ")}. </>}
                    {r.tools_matched.length > 0 && (
                      <>Tools: {r.tools_matched.join(", ")} ({r.tools_matched.length} of {r.tools_total}).</>
                    )}
                    {r.titles_matched.length === 0 && r.tools_matched.length === 0 && <>Matched on the wording of your resume.</>}
                  </p>
                </div>
              ))}
              <p className="legend">
                Fit blends how similar your resume is to each role, the tools you mention and job titles found in it.
                Click a role to see what it needs.
                {recs[0].fit_percent < 45 && " The evidence is thin, so adding titles and tools will sharpen this."}
              </p>
            </>
          )}
        </div>
      )}
      {role && (
        <div className="role-profile">
          <h3>{role.title}</h3>
                    {role.ai_generated && (
            <p className="ai-note">
              ✨ AI-generated profile, not from O*NET. It can contain mistakes, so check it against real job postings.
            </p>
          )}
          <p className="role-desc">{role.description}</p>
          {role.job_titles.length > 0 && (
            <p className="label">Also called: {role.job_titles.slice(0, 8).join(" · ")}</p>
          )}

          <h4>Key skills</h4>
          <p className="legend">Bar = how important the skill is for this role (0-100). Tick the ones you already have.</p>
          {renderBars(role.skills, "s")}
          {role.skills.length > 0 && (
            <p className="label">You ticked {tickCount(role.skills, "s")} of {role.skills.length} skills.</p>
          )}

          <h4>Knowledge areas</h4>
          {renderBars(role.knowledge, "k")}
          {role.knowledge.length > 0 && (
            <p className="label">You ticked {tickCount(role.knowledge, "k")} of {role.knowledge.length} knowledge areas.</p>
          )}

          <h4>Tools and software</h4>
          {role.software.length === 0 ? (
            <p className="label">No specific software is listed for this role.</p>
          ) : (
            <>
              <div className="tags">
                {role.software.map((s) => {
                  const st = statusByName[s.name];
                  const cls = st === "have" ? "green" : st === "missing" ? "red" : "blue";
                  return (
                    <span key={s.name} className={`tag ${cls}`} title={s.category}>
                      {st === "have" ? "✓ " : ""}
                      {s.name}
                      {s.hot ? " 🔥" : ""}
                      {s.in_demand ? " ●" : ""}
                    </span>
                  );
                })}
              </div>
                            {!role.ai_generated && (
                <p className="legend">🔥 hot technology across all jobs · ● in demand for this role</p>
              )}
              {compare ? (
                <p className="label">
                  Your resume mentions <strong>{compare.matched}</strong> of {compare.total} tools
                  {compare.percent !== null ? ` (weighted score ${compare.percent}%)` : ""}.
                  {compare.missing_top.length > 0 && <> Worth learning first: {compare.missing_top.join(", ")}.</>}
                </p>
              ) : (
                <p className="label">Analyze a resume above to see which of these tools you already mention.</p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}