import { useEffect, useState } from "react";
import { fetchEvalSummary, runLoadSim, type EvalModelEntry, type LoadSimResponse } from "./api";

export function OpsPanel({ defaultProvider }: { defaultProvider: string }) {
  const [models, setModels] = useState<EvalModelEntry[]>([]);
  const [evalErr, setEvalErr] = useState<string | null>(null);
  const [requests, setRequests] = useState(24);
  const [provider, setProvider] = useState(defaultProvider);
  const [useCache, setUseCache] = useState(true);
  const [loading, setLoading] = useState(false);
  const [simErr, setSimErr] = useState<string | null>(null);
  const [sim, setSim] = useState<LoadSimResponse | null>(null);

  useEffect(() => {
    fetchEvalSummary()
      .then((d) => setModels(Object.values(d.models ?? {})))
      .catch((e) => setEvalErr(e instanceof Error ? e.message : "Failed to load benchmarks"));
  }, []);

  async function triggerBurst() {
    setLoading(true);
    setSimErr(null);
    try {
      setSim(await runLoadSim(requests, provider, useCache));
    } catch (e) {
      setSimErr(e instanceof Error ? e.message : "Load simulation failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="cards">
      <div className="card">
        <h3>Monsoon Burst Load Simulator</h3>
        <div className="ops-controls">
          <select value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="ollama_bge_m3">ollama_bge_m3</option>
            <option value="ollama_qwen3">ollama_qwen3</option>
          </select>
          <select value={requests} onChange={(e) => setRequests(Number(e.target.value))}>
            <option value={12}>12 requests</option>
            <option value={24}>24 requests</option>
            <option value={48}>48 requests</option>
          </select>
          <label className="check-inline">
            <input type="checkbox" checked={useCache} onChange={(e) => setUseCache(e.target.checked)} />
            In-memory cache
          </label>
          <button className="primary" onClick={triggerBurst} disabled={loading}>
            {loading ? "Simulating..." : "Run Burst"}
          </button>
        </div>

        {simErr && <div className="banner abstain">{simErr}</div>}

        {sim && (
          <div className="kpi-grid">
            <div className="kpi"><span>Throughput</span><strong>{sim.qps} QPS</strong></div>
            <div className="kpi"><span>p50 Latency</span><strong>{sim.p50_ms} ms</strong></div>
            <div className="kpi"><span>p95 / p99</span><strong>{sim.p95_ms} / {sim.p99_ms} ms</strong></div>
            <div className="kpi"><span>Cache Hit Ratio</span><strong>{(sim.cache_hit_ratio * 100).toFixed(1)}%</strong></div>
            <div className="kpi"><span>Abstain Rate</span><strong>{(sim.abstain_rate * 100).toFixed(1)}%</strong></div>
            <div className="kpi"><span>Wall Time</span><strong>{sim.total_ms} ms</strong></div>
          </div>
        )}
      </div>

      <div className="card">
        <h3>Frozen 384-Query Benchmark Scorecard</h3>
        {evalErr && <div className="banner abstain">{evalErr}</div>}
        {models.length > 0 && (
          <div style={{ overflowX: "auto" }}>
            <table className="bench-table">
              <thead>
                <tr>
                  <th>Provider</th>
                  <th>EN Top-1</th>
                  <th>EN Top-3</th>
                  <th>Indic Top-3</th>
                  <th>EN/OOB Bal.</th>
                  <th>EN / Indic Floor</th>
                  <th>Eval Time</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.provider}>
                    <td><strong>{m.provider}</strong></td>
                    <td>{(m.test_top1_crop_acc * 100).toFixed(1)}%</td>
                    <td>{(m.test_top3_crop_acc * 100).toFixed(1)}%</td>
                    <td>{(m.crosslingual_top3_crop_acc * 100).toFixed(1)}%</td>
                    <td>{(m.calibrated_gates.en.bal_acc * 100).toFixed(1)}%</td>
                    <td>{m.calibrated_gates.en.floor} / {m.calibrated_gates.indic_floor_p15}</td>
                    <td>{m.elapsed_s}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
