import type { AdviseResponse } from "../api/kisansetuV2";

export function AdvisoryCardV2({ data }: { data: AdviseResponse }) {
  const badge =
    data.status === "verified"
      ? `Verified #${data.ticket_id}`
      : data.status === "kcc"
      ? `${data.crop ?? "KCC"}${data.state ? ` · ${data.state}` : ""}`
      : `Escalated #${data.ticket_id}`;

  return (
    <article className="card v2-card">
      <div className="v2-badges">
        <span className="pill">{badge}</span>
        <span className="v2-tag">{data.lang}</span>
        {data.pivot && <span className="v2-tag">pivot: {data.pivot}</span>}
        <span className="v2-cos">cos={data.cos.toFixed(3)}</span>
      </div>

      <p className="v2-answer">{data.answer}</p>

      {data.cautions && data.cautions.length > 0 && (
        <div className="banner abstain" style={{ marginTop: 12 }}>
          {data.cautions.map((c, i) => (
            <div key={i}>{c}</div>
          ))}
        </div>
      )}

      {data.weather && (
        <div className="banner ok" style={{ marginTop: 12 }}>
          {data.weather}
        </div>
      )}

      {data.status === "abstain" && data.reasons && (
        <div className="meta" style={{ marginTop: 10 }}>
          <span>Reason: {data.reasons}</span>
        </div>
      )}
    </article>
  );
}
