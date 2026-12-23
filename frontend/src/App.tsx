import { useEffect, useMemo, useRef, useState } from "react";
import {
  fetchUmapPoints,
  runArena,
  runSearch,
  streamSearch,
  type ArenaResponse,
  type SearchResponse,
  type UmapPoint,
} from "./api";

type Tab = "console" | "arena" | "waterfall" | "nebula";

const PRESETS = [
  "गेहूं में पीला रतुआ रोग",
  "cotton leaf curl whitefly spray dosage",
  "asked for plant protection",
  "dragon fruit export subsidy",
];

const CROP_COLORS = ["#D9F950", "#60A5FA", "#F472B6", "#FBBF24", "#34D399", "#A78BFA"];

function cropColor(crop: string) {
  let h = 0;
  for (let i = 0; i < crop.length; i++) h = (h * 31 + crop.charCodeAt(i)) >>> 0;
  return CROP_COLORS[h % CROP_COLORS.length];
}

export default function App() {
  const [tab, setTab] = useState<Tab>("console");
  const [query, setQuery] = useState(PRESETS[0]);
  const [provider, setProvider] = useState("ollama_qwen3");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [arena, setArena] = useState<ArenaResponse | null>(null);
  const [stages, setStages] = useState<{ stage: string; ms: number }[]>([]);
  const [points, setPoints] = useState<UmapPoint[]>([]);
  const [marginThreshold, setMarginThreshold] = useState(0.05);
  const [enforceSpecificity, setEnforceSpecificity] = useState(true);
  const [seasonFilter, setSeasonFilter] = useState("ALL");
  const [rot, setRot] = useState({ yaw: 0.55, pitch: 0.35 });
  const dragRef = useRef<{ x: number; y: number } | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stopStreamRef = useRef<(() => void) | null>(null);

  useEffect(() => () => stopStreamRef.current?.(), []);

  useEffect(() => {
    if (tab === "nebula" && points.length === 0) {
      fetchUmapPoints(2236)
        .then(setPoints)
        .catch((e) => setError(e instanceof Error ? e.message : "UMAP load failed"));
    }
  }, [tab, points.length]);

  const hitIds = useMemo(() => new Set((result?.hits ?? []).map((h) => h.id)), [result]);

  const simulatedAbstain = useMemo(() => {
    if (!result) return false;
    const specBlock = enforceSpecificity && result.specificity_warning;
    return result.hits.length === 0 || specBlock || result.crop_margin < marginThreshold;
  }, [result, enforceSpecificity, marginThreshold]);

  const statePulse = useMemo(() => {
    const counts = new Map<string, number>();
    for (const h of result?.hits ?? []) {
      const key = [h.state, h.district].filter(Boolean).join(" · ") || "KCC Archive";
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [result]);

  useEffect(() => {
    if (tab !== "nebula" || !canvasRef.current || points.length === 0) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const cosY = Math.cos(rot.yaw);
    const sinY = Math.sin(rot.yaw);
    const cosX = Math.cos(rot.pitch);
    const sinX = Math.sin(rot.pitch);

    const visible =
      seasonFilter === "ALL" ? points : points.filter((p) => p.crop.toLowerCase().includes(seasonFilter.toLowerCase()));

    for (const p of visible) {
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      const scale = 260 / (z2 + 22);
      const sx = w / 2 + x1 * scale;
      const sy = h / 2 + y2 * scale;
      const isHit = hitIds.has(p.id);

      ctx.fillStyle = isHit ? "#D9F950" : cropColor(p.crop);
      ctx.globalAlpha = isHit ? 1 : 0.55;
      ctx.beginPath();
      ctx.arc(sx, sy, isHit ? 6 : 2.1, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }, [tab, points, rot, hitIds, seasonFilter]);

  async function execute(nextQuery = query) {
    setError(null);
    setLoading(true);
    setStages([]);
    stopStreamRef.current?.();
    try {
      if (tab === "arena") {
        setArena(await runArena(nextQuery));
      } else if (tab === "waterfall") {
        stopStreamRef.current = streamSearch(
          nextQuery,
          provider,
          (stage, ms) => setStages((prev) => [...prev, { stage, ms }]),
          (data) => {
            setResult(data);
            setLoading(false);
          },
          (msg) => {
            setError(msg);
            setLoading(false);
          },
        );
        return;
      } else {
        setResult(await runSearch(nextQuery, provider));
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      if (tab !== "waterfall") setLoading(false);
    }
  }

  const maxMs = Math.max(1, result?.timings_ms.total ?? 1);

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <span>KisanSetu v2</span>
          <span className="pill">Qdrant RRF + 3D Nebula</span>
        </div>
        <nav className="tabs">
          {(["console", "arena", "waterfall", "nebula"] as Tab[]).map((t) => (
            <button key={t} className={`tab ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>
              {t === "console"
                ? "Agent Console"
                : t === "arena"
                  ? "Model Arena"
                  : t === "waterfall"
                    ? "Latency Waterfall"
                    : "3D Nebula & Sim"}
            </button>
          ))}
        </nav>
      </header>

      <section className="panel">
        <div className="controls">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && execute()}
            placeholder="Enter farmer query in Hindi, English, or Indic script..."
          />
          <select value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="ollama_qwen3">ollama_qwen3 (1024d)</option>
            <option value="ollama_bge_m3">ollama_bge_m3 (1024d)</option>
          </select>
          <button className="primary" onClick={() => execute()} disabled={loading}>
            {loading ? "Running..." : "Retrieve"}
          </button>
        </div>

        <div className="presets">
          {PRESETS.map((p) => (
            <button
              key={p}
              className="preset"
              onClick={() => {
                setQuery(p);
                execute(p);
              }}
            >
              {p}
            </button>
          ))}
        </div>

        {error && <div className="banner abstain">{error}</div>}

        {tab === "console" && result && (
          <>
            <div className={`banner ${result.abstain ? "abstain" : "ok"}`}>
              {result.abstain
                ? `ABSTAIN & ESCALATE — crop_margin=${result.crop_margin} · specificity_warning=${String(result.specificity_warning)}`
                : `VERBATIM ADVISORY READY — crop_margin=${result.crop_margin} · ${result.timings_ms.total}ms`}
            </div>
            <div className="cards">
              {result.hits.map((h) => (
                <article className="card" key={`${h.id}-${h.rank}`}>
                  <div className="meta">
                    <span>#{h.rank}</span>
                    <span>Crop: {h.crop}</span>
                    <span>Category: {h.category}</span>
                    <span>RRF: {h.score.toFixed(4)}</span>
                    {h.state && <span>{h.state}</span>}
                  </div>
                  <div><strong>Archived Query:</strong> {h.query}</div>
                  <div style={{ marginTop: 6 }}>{h.answer}</div>
                </article>
              ))}
            </div>
          </>
        )}

        {tab === "arena" && arena && (
          <div className="arena-grid">
            {Object.entries(arena.results).map(([name, val]) => (
              <div className="card" key={name}>
                <h3>{name}</h3>
                {"error" in val ? (
                  <div className="banner abstain">{val.error}</div>
                ) : (
                  <>
                    <div className={`banner ${val.abstain ? "abstain" : "ok"}`}>
                      {val.abstain ? "Abstain" : "Pass"} · margin {val.crop_margin} · {val.timings_ms.total}ms
                    </div>
                    {val.hits.slice(0, 2).map((h) => (
                      <div key={h.id} style={{ marginTop: 10 }}>
                        <div className="meta">#{h.rank} · {h.crop} · {h.score.toFixed(4)}</div>
                        <div>{h.query}</div>
                      </div>
                    ))}
                  </>
                )}
              </div>
            ))}
          </div>
        )}

        {tab === "waterfall" && (
          <div className="card" style={{ marginTop: 16 }}>
            <h3>SSE Pipeline Trace</h3>
            {stages.map((s, i) => (
              <div className="meta" key={`${s.stage}-${i}`}>
                <span>Stage: {s.stage}</span>
                <span>+{s.ms}ms</span>
              </div>
            ))}
            {result && (
              <>
                {(["embed", "qdrant_rrf", "total"] as const).map((k) => {
                  const v = result.timings_ms[k];
                  return (
                    <div className="bar-row" key={k}>
                      <span>{k}</span>
                      <div className="bar-track">
                        <div className="bar-fill" style={{ width: `${Math.min(100, (v / maxMs) * 100)}%` }} />
                      </div>
                      <span>{v}ms</span>
                    </div>
                  );
                })}
              </>
            )}
          </div>
        )}

        {tab === "nebula" && (
          <div className="sim-grid">
            <div className="canvas-box">
              <canvas
                ref={canvasRef}
                width={680}
                height={420}
                style={{ width: "100%", height: "auto", display: "block", cursor: "grab" }}
                onPointerDown={(e) => {
                  dragRef.current = { x: e.clientX, y: e.clientY };
                }}
                onPointerMove={(e) => {
                  if (!dragRef.current) return;
                  const dx = e.clientX - dragRef.current.x;
                  const dy = e.clientY - dragRef.current.y;
                  dragRef.current = { x: e.clientX, y: e.clientY };
                  setRot((r) => ({ yaw: r.yaw + dx * 0.01, pitch: r.pitch + dy * 0.01 }));
                }}
                onPointerUp={() => {
                  dragRef.current = null;
                }}
              />
            </div>

            <div className="card">
              <h3>Calibration & Geospatial Pulse</h3>
              <div className="slider-row">
                <label htmlFor="margin-slider">Crop-Consensus Margin Floor</label>
                <span>{marginThreshold.toFixed(2)}</span>
              </div>
              <input
                id="margin-slider"
                type="range"
                min={0}
                max={0.5}
                step={0.01}
                value={marginThreshold}
                onChange={(e) => setMarginThreshold(parseFloat(e.target.value))}
                style={{ width: "100%" }}
              />

              <label style={{ display: "flex", gap: 8, marginTop: 12, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={enforceSpecificity}
                  onChange={(e) => setEnforceSpecificity(e.target.checked)}
                />
                Enforce specificity guard
              </label>

              <div className="slider-row">
                <label htmlFor="crop-filter">Cluster Slice</label>
                <select id="crop-filter" value={seasonFilter} onChange={(e) => setSeasonFilter(e.target.value)}>
                  <option value="ALL">All ({points.length})</option>
                  <option value="Wheat">Wheat</option>
                  <option value="Paddy">Paddy</option>
                  <option value="Cotton">Cotton</option>
                  <option value="Tomato">Tomato</option>
                </select>
              </div>

              {result && (
                <div className={`banner ${simulatedAbstain ? "abstain" : "ok"}`}>
                  Simulated Gate: {simulatedAbstain ? "ABSTAIN" : "PASS"} · margin {result.crop_margin}
                </div>
              )}

              <div className="state-bars">
                {statePulse.map(([loc, count]) => (
                  <div className="meta" key={loc}>
                    <span>{loc}</span>
                    <strong>{count} hit(s)</strong>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
