import { useEffect, useMemo, useRef, useState } from "react";
import type { SearchResponse, UmapPoint } from "../api";

interface NebulaSimProps {
  points: UmapPoint[];
  result: SearchResponse | null;
  cosineFloor: number;
  setCosineFloor: (v: number) => void;
  enforceSpecificity: boolean;
  setEnforceSpecificity: (v: boolean) => void;
  cropFilter: string;
  setCropFilter: (v: string) => void;
}

interface Projected {
  p: UmapPoint;
  sx: number;
  sy: number;
  z: number;
  isHit: boolean;
  rank: number | null;
}

const CROP_PALETTE: Record<string, string> = {
  wheat: "#E8B949",
  paddy: "#52C48A",
  cotton: "#68A8F8",
  tomato: "#E86A58",
};
const FALLBACK_COLORS = ["#C084FC", "#F472B6", "#38BDF8", "#A3E635", "#FB923C"];

function colorForCrop(crop: string): string {
  const low = crop.toLowerCase();
  for (const [k, v] of Object.entries(CROP_PALETTE)) {
    if (low.includes(k)) return v;
  }
  let h = 0;
  for (let i = 0; i < crop.length; i++) h = (h * 31 + crop.charCodeAt(i)) >>> 0;
  return FALLBACK_COLORS[h % FALLBACK_COLORS.length];
}

export function NebulaSim({
  points,
  result,
  cosineFloor,
  setCosineFloor,
  enforceSpecificity,
  setEnforceSpecificity,
  cropFilter,
  setCropFilter,
}: NebulaSimProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const projectedRef = useRef<Projected[]>([]);
  const dragRef = useRef<{ x: number; y: number } | null>(null);

  const [rot, setRot] = useState({ yaw: 0.6, pitch: 0.35 });
  const [zoom, setZoom] = useState(1.0);
  const [autoSpin, setAutoSpin] = useState(true);
  const [hovered, setHovered] = useState<{ point: UmapPoint; x: number; y: number; rank: number | null } | null>(null);

  // Center & normalize raw UMAP coordinates so the cloud always fills the viewport cleanly
  const normalized = useMemo(() => {
    if (points.length === 0) return [];
    let mx = 0, my = 0, mz = 0;
    for (const p of points) {
      mx += p.x; my += p.y; mz += p.z;
    }
    mx /= points.length; my /= points.length; mz /= points.length;
    let maxR = 1e-6;
    for (const p of points) {
      const r = Math.hypot(p.x - mx, p.y - my, p.z - mz);
      if (r > maxR) maxR = r;
    }
    return points.map((p) => ({
      raw: p,
      nx: (p.x - mx) / maxR,
      ny: (p.y - my) / maxR,
      nz: (p.z - mz) / maxR,
    }));
  }, [points]);

  const hitRankMap = useMemo(() => {
    const m = new Map<string | number, number>();
    for (const h of result?.hits ?? []) m.set(h.id, h.rank);
    return m;
  }, [result]);

  const simulatedAbstain = useMemo(() => {
    if (!result) return false;
    const specBlock = enforceSpecificity && result.specificity_warning;
    return result.hits.length === 0 || specBlock || result.top1_dense_cosine < cosineFloor;
  }, [result, enforceSpecificity, cosineFloor]);

  const statePulse = useMemo(() => {
    const counts = new Map<string, number>();
    for (const h of result?.hits ?? []) {
      const key = [h.state, h.district].filter(Boolean).join(" · ") || "KCC Archive";
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [result]);

  // Gentle auto-orbit when idle
  useEffect(() => {
    if (!autoSpin) return;
    let raf = 0;
    const tick = () => {
      if (!dragRef.current) {
        setRot((r) => ({ ...r, yaw: r.yaw + 0.003 }));
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [autoSpin]);

  // HiDPI crisp render loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || normalized.length === 0) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const cssW = canvas.clientWidth || 700;
    const cssH = canvas.clientHeight || 460;
    if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    // Subtle radial backdrop
    const grad = ctx.createRadialGradient(cssW / 2, cssH / 2, 20, cssW / 2, cssH / 2, cssW * 0.6);
    grad.addColorStop(0, "#241E1B");
    grad.addColorStop(1, "#151210");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, cssW, cssH);

    // Subtle reference crosshair
    ctx.strokeStyle = "rgba(250, 246, 241, 0.06)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(cssW / 2, 24);
    ctx.lineTo(cssW / 2, cssH - 24);
    ctx.moveTo(24, cssH / 2);
    ctx.lineTo(cssW - 24, cssH / 2);
    ctx.stroke();

    const cosY = Math.cos(rot.yaw), sinY = Math.sin(rot.yaw);
    const cosX = Math.cos(rot.pitch), sinX = Math.sin(rot.pitch);
    const baseScale = Math.min(cssW, cssH) * 0.42 * zoom;

    const proj: Projected[] = [];
    for (const item of normalized) {
      if (cropFilter !== "ALL" && !item.raw.crop.toLowerCase().includes(cropFilter.toLowerCase())) {
        continue;
      }
      const x1 = item.nx * cosY - item.nz * sinY;
      const z1 = item.nx * sinY + item.nz * cosY;
      const y2 = item.ny * cosX - z1 * sinX;
      const z2 = item.ny * sinX + z1 * cosX;

      const persp = 2.6 / (2.6 - z2 * 0.75);
      const sx = cssW / 2 + x1 * baseScale * persp;
      const sy = cssH / 2 + y2 * baseScale * persp;
      const rank = hitRankMap.get(item.raw.id) ?? null;

      proj.push({ p: item.raw, sx, sy, z: z2, isHit: rank !== null, rank });
    }

    // Painter's algorithm: draw back-to-front so foreground points stay crisp
    proj.sort((a, b) => a.z - b.z);
    projectedRef.current = proj;

    for (const pt of proj) {
      if (pt.isHit) continue;
      const depthAlpha = Math.max(0.22, Math.min(0.92, 0.55 + pt.z * 0.35));
      const radius = Math.max(1.6, 2.3 + pt.z * 0.9);
      ctx.fillStyle = colorForCrop(pt.p.crop);
      ctx.globalAlpha = depthAlpha;
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, radius, 0, Math.PI * 2);
      ctx.fill();
    }

    // Draw retrieved hits on top with glowing halos + rank badges
    ctx.globalAlpha = 1;
    const hits = proj.filter((pt) => pt.isHit);
    for (const pt of hits) {
      ctx.strokeStyle = "rgba(217, 249, 80, 0.45)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, 10, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = "#D9F950";
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, 5, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#FAF6F1";
      ctx.font = "600 11px 'DM Sans', sans-serif";
      ctx.fillText(`#${pt.rank}`, pt.sx + 9, pt.sy + 4);
    }
  }, [normalized, rot, zoom, cropFilter, hitRankMap]);

  function handlePointerMove(e: React.PointerEvent<HTMLCanvasElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;

    if (dragRef.current) {
      const dx = e.clientX - dragRef.current.x;
      const dy = e.clientY - dragRef.current.y;
      dragRef.current = { x: e.clientX, y: e.clientY };
      setRot((r) => ({ yaw: r.yaw + dx * 0.009, pitch: Math.max(-1.4, Math.min(1.4, r.pitch + dy * 0.009)) }));
      return;
    }

    // Nearest point hit-test for hover tooltip
    let best: Projected | null = null;
    let bestDist = 14;
    for (const pt of projectedRef.current) {
      const d = Math.hypot(pt.sx - mx, pt.sy - my);
      if (d < bestDist) {
        bestDist = d;
        best = pt;
      }
    }
    setHovered(best ? { point: best.p, x: mx, y: my, rank: best.rank } : null);
  }

  return (
    <div className="sim-grid">
      <div className="nebula-stage">
        <div className="nebula-hud-top">
          <span className="nebula-hint">Drag to orbit · Scroll to zoom · Hover any dot to inspect</span>
          <div className="nebula-tools">
            <button type="button" className="nebula-btn" onClick={() => setZoom((z) => Math.min(2.4, +(z + 0.2).toFixed(2)))}>+</button>
            <button type="button" className="nebula-btn" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.2).toFixed(2)))}>−</button>
            <button type="button" className="nebula-btn" onClick={() => setAutoSpin((s) => !s)}>
              {autoSpin ? "Pause" : "Spin"}
            </button>
            <button type="button" className="nebula-btn" onClick={() => { setRot({ yaw: 0.6, pitch: 0.35 }); setZoom(1.0); }}>
              Reset
            </button>
          </div>
        </div>

        <canvas
          ref={canvasRef}
          className="nebula-canvas"
          onPointerDown={(e) => {
            setAutoSpin(false);
            dragRef.current = { x: e.clientX, y: e.clientY };
          }}
          onPointerMove={handlePointerMove}
          onPointerUp={() => { dragRef.current = null; }}
          onPointerLeave={() => { dragRef.current = null; setHovered(null); }}
          onWheel={(e) => {
            e.preventDefault();
            setZoom((z) => Math.max(0.5, Math.min(2.4, +(z - e.deltaY * 0.001).toFixed(2))));
          }}
        />

        {hovered && (
          <div
            className="nebula-tooltip"
            style={{ left: Math.min(hovered.x + 14, 420), top: Math.max(hovered.y - 12, 48) }}
          >
            <div className="nebula-tt-head">
              <strong>{hovered.point.crop || "KCC Record"}</strong>
              {hovered.rank !== null && <span className="nebula-tt-hit">Hit #{hovered.rank}</span>}
            </div>
            <div className="nebula-tt-id">ID: {hovered.point.id}</div>
          </div>
        )}

        <div className="nebula-legend">
          {(["ALL", "Wheat", "Paddy", "Cotton", "Tomato"] as const).map((c) => (
            <button
              key={c}
              type="button"
              className={`legend-pill ${cropFilter === c ? "active" : ""}`}
              onClick={() => setCropFilter(c)}
            >
              {c !== "ALL" && <span className="legend-dot" style={{ background: colorForCrop(c) }} />}
              {c === "ALL" ? `All (${points.length})` : c}
            </button>
          ))}
          <span className="legend-hit-key">
            <span className="legend-dot" style={{ background: "#D9F950" }} /> Query Hits
          </span>
        </div>
      </div>

      <div className="card sim-controls-card">
        <span className="eyebrow-dark">Interactive Threshold Simulator</span>
        <h3 style={{ margin: "6px 0 4px" }}>Calibration & Geospatial Pulse</h3>
        <p className="muted-copy" style={{ marginBottom: 14 }}>
          Slide the cosine floor to see when KisanSetu answers directly vs. abstains and escalates to an agronomist.
        </p>

        <div className="slider-row">
          <label htmlFor="cos-slider">Dense Cosine Floor</label>
          <span className="cos-readout">{cosineFloor.toFixed(3)}</span>
        </div>
        <input
          id="cos-slider"
          className="terra-slider"
          type="range"
          min={0.4}
          max={0.85}
          step={0.005}
          value={cosineFloor}
          onChange={(e) => setCosineFloor(parseFloat(e.target.value))}
        />

        <label className="terra-check">
          <input
            type="checkbox"
            checked={enforceSpecificity}
            onChange={(e) => setEnforceSpecificity(e.target.checked)}
          />
          <span>Enforce specificity guard (blocks vague queries)</span>
        </label>

        {result ? (
          <div className={`banner ${simulatedAbstain ? "abstain" : "ok"}`}>
            Simulated Gate: {simulatedAbstain ? "ABSTAIN & ESCALATE" : "PASS (VERBATIM)"} · cos {result.top1_dense_cosine.toFixed(3)} vs {cosineFloor.toFixed(3)}
          </div>
        ) : (
          <div className="banner ok" style={{ opacity: 0.8 }}>
            Run a query above to highlight its nearest neighbors in 3D space.
          </div>
        )}

        {statePulse.length > 0 && (
          <div className="state-bars">
            <span className="eyebrow-dark" style={{ marginTop: 8 }}>Retrieved Source Regions</span>
            {statePulse.map(([loc, count]) => (
              <div className="state-bar-row" key={loc}>
                <span>{loc}</span>
                <strong>{count} hit(s)</strong>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
