import type { AdviseResponse } from "../api/kisansetuV2";

export function AdvisoryCardV2({ data }: { data: AdviseResponse }) {
  const badge =
    data.status === "verified"
      ? `Verified #${data.ticket_id}`
      : data.status === "kcc"
      ? `${data.crop ?? "KCC"} · ${data.state ?? ""}`
      : `Escalated #${data.ticket_id}`;

  return (
    <article className="rounded-2xl border border-black/10 bg-[#FAF7F6] p-5 text-neutral-900">
      <div className="flex flex-wrap items-center gap-2 text-xs font-medium">
        <span className="rounded-full bg-[#D9F950] px-3 py-1 text-black">{badge}</span>
        <span className="rounded-full bg-rose-100 px-2.5 py-1 text-rose-900">{data.lang}</span>
        {data.pivot && (
          <span className="rounded-full border border-black/15 px-2.5 py-1">
            pivot: {data.pivot}
          </span>
        )}
        <span className="ml-auto font-mono text-neutral-600">cos={data.cos.toFixed(3)}</span>
      </div>

      <p className="mt-3 whitespace-pre-wrap text-base leading-relaxed">{data.answer}</p>

      {data.cautions && data.cautions.length > 0 && (
        <div className="mt-3 space-y-1.5 rounded-xl bg-amber-100/80 p-3 text-sm text-amber-950">
          {data.cautions.map((c, i) => (
            <p key={i}>{c}</p>
          ))}
        </div>
      )}

      {data.weather && (
        <p className="mt-3 rounded-xl bg-sky-100/70 px-3 py-2 text-sm text-sky-950">
          {data.weather}
        </p>
      )}

      {data.status === "abstain" && data.reasons && (
        <p className="mt-2 text-xs text-neutral-600">Reason: {data.reasons}</p>
      )}
    </article>
  );
}
