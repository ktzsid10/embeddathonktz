import { useEffect, useState } from "react";
import {
  type EscalationTicket,
  type MemoryStats,
  fetchStats,
  fetchTickets,
  replyTicket,
  revokeVerified,
} from "../api/kisansetuV2";

export function AgronomistQueueV2({ onMutated }: { onMutated?: () => void }) {
  const [stats, setStats] = useState<MemoryStats | null>(null);
  const [tickets, setTickets] = useState<EscalationTicket[]>([]);
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const [busyId, setBusyId] = useState<number | null>(null);

  async function reload() {
    const [s, t] = await Promise.all([fetchStats(), fetchTickets(20)]);
    setStats(s);
    setTickets(t.filter((x) => x.status === "open"));
  }

  useEffect(() => {
    void reload();
  }, []);

  async function handleReply(id: number) {
    const ans = (drafts[id] ?? "").trim();
    if (!ans) return;
    setBusyId(id);
    try {
      await replyTicket(id, ans);
      setDrafts((d) => ({ ...d, [id]: "" }));
      await reload();
      onMutated?.();
    } finally {
      setBusyId(null);
    }
  }

  async function handleRevoke(id: number) {
    setBusyId(id);
    try {
      await revokeVerified(id);
      await reload();
      onMutated?.();
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="v2-queue">
      <div className="v2-queue-head">
        <h2 style={{ margin: 0 }}>Agronomist Queue</h2>
        <button className="preset" onClick={() => void reload()}>
          Refresh
        </button>
      </div>

      {stats && (
        <div className="v2-stats-grid">
          {(["open", "resolved", "revoked", "indexed", "en_pivots"] as const).map((k) => (
            <div key={k} className="v2-stat-box">
              <div className="v2-stat-val">{stats[k]}</div>
              <div className="v2-stat-lbl">{k}</div>
            </div>
          ))}
        </div>
      )}

      <div className="cards">
        {tickets.map((t) => (
          <div key={t.id} className="card v2-ticket">
            <div className="meta">
              <strong>#{t.id} · {t.lang}</strong>
              <span>{t.reason} (cos={t.cos.toFixed(2)})</span>
            </div>
            <div className="v2-ticket-q">{t.query}</div>
            <div className="v2-reply-row">
              <input
                value={drafts[t.id] ?? ""}
                onChange={(e) => setDrafts((d) => ({ ...d, [t.id]: e.target.value }))}
                placeholder="Verified agronomist answer..."
              />
              <button
                className="primary"
                disabled={busyId === t.id}
                onClick={() => void handleReply(t.id)}
              >
                Reply & Index
              </button>
              <button
                className="preset"
                disabled={busyId === t.id}
                onClick={() => void handleRevoke(t.id)}
              >
                Revoke
              </button>
            </div>
          </div>
        ))}
        {tickets.length === 0 && <div className="meta">No open escalations.</div>}
      </div>
    </section>
  );
}
