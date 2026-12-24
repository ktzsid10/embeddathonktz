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
    <section className="space-y-4 rounded-2xl border border-black/10 bg-[#FAF7F6] p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Agronomist Queue</h2>
        <button
          onClick={() => void reload()}
          className="rounded-lg border border-black/15 px-3 py-1 text-xs hover:bg-black/5"
        >
          Refresh
        </button>
      </div>

      {stats && (
        <div className="grid grid-cols-5 gap-2 text-center text-xs">
          {(["open", "resolved", "revoked", "indexed", "en_pivots"] as const).map((k) => (
            <div key={k} className="rounded-xl bg-rose-100/70 p-2">
              <div className="text-base font-semibold">{stats[k]}</div>
              <div className="text-neutral-600">{k}</div>
            </div>
          ))}
        </div>
      )}

      <div className="space-y-3">
        {tickets.map((t) => (
          <div key={t.id} className="space-y-2 rounded-xl border border-black/10 bg-white/70 p-3">
            <div className="flex items-center justify-between text-xs text-neutral-600">
              <span className="font-mono font-semibold text-black">#{t.id} · {t.lang}</span>
              <span>{t.reason} (cos={t.cos.toFixed(2)})</span>
            </div>
            <p className="text-sm font-medium">{t.query}</p>
            <div className="flex gap-2">
              <input
                value={drafts[t.id] ?? ""}
                onChange={(e) => setDrafts((d) => ({ ...d, [t.id]: e.target.value }))}
                placeholder="Verified agronomist answer..."
                className="flex-1 rounded-lg border border-black/15 bg-white px-3 py-1.5 text-sm"
              />
              <button
                disabled={busyId === t.id}
                onClick={() => void handleReply(t.id)}
                className="rounded-lg bg-[#D9F950] px-3 py-1.5 text-sm font-medium text-black disabled:opacity-50"
              >
                Reply & Index
              </button>
              <button
                disabled={busyId === t.id}
                onClick={() => void handleRevoke(t.id)}
                className="rounded-lg border border-rose-300 px-2.5 py-1.5 text-xs text-rose-800 disabled:opacity-50"
              >
                Revoke
              </button>
            </div>
          </div>
        ))}
        {tickets.length === 0 && (
          <p className="text-sm text-neutral-600">No open escalations.</p>
        )}
      </div>
    </section>
  );
}
