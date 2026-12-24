import { useState } from "react";

const CROPS = [
  { label: "Wheat (गेहूं)", value: "wheat" },
  { label: "Cotton (कपास)", value: "cotton" },
  { label: "Paddy (धान)", value: "paddy" },
  { label: "Tomato (टमाटर)", value: "tomato" },
];

const SYMPTOMS = [
  { label: "Yellow Rust", value: "yellow rust" },
  { label: "Whitefly", value: "whitefly control" },
  { label: "Leaf Blight", value: "leaf blight" },
  { label: "Stem Borer", value: "stem borer" },
];

export function AdvisoryEmptyState({ onAsk }: { onAsk: (q: string) => void }) {
  const [crop, setCrop] = useState(CROPS[0].value);
  const [symptom, setSymptom] = useState(SYMPTOMS[0].value);

  return (
    <div className="empty-grid">
      <section className="card guided-card">
        <div className="guided-head">
          <span className="eyebrow-dark">Guided Query Builder</span>
          <h3>Not sure how to phrase it?</h3>
          <p className="muted-copy">
            Pick your crop and field symptom to run a safety-checked advisory lookup immediately.
          </p>
        </div>

        <div className="guided-row">
          <div className="guided-group">
            <span className="guided-label">1. Crop</span>
            <div className="chip-row">
              {CROPS.map((c) => (
                <button
                  key={c.value}
                  type="button"
                  className={`chip ${crop === c.value ? "active" : ""}`}
                  onClick={() => setCrop(c.value)}
                >
                  {c.label}
                </button>
              ))}
            </div>
          </div>

          <div className="guided-group">
            <span className="guided-label">2. Symptom / Pest</span>
            <div className="chip-row">
              {SYMPTOMS.map((s) => (
                <button
                  key={s.value}
                  type="button"
                  className={`chip ${symptom === s.value ? "active" : ""}`}
                  onClick={() => setSymptom(s.value)}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="guided-footer">
          <span className="guided-preview">
            Query: <strong>{symptom} in {crop}</strong>
          </span>
          <button
            type="button"
            className="primary"
            onClick={() => onAsk(`${symptom} in ${crop}`)}
          >
            Run Guided Advisory
          </button>
        </div>
      </section>

      <div className="pillars-grid">
        <article className="card pillar-card">
          <span className="eyebrow-dark">01 · Active Learning</span>
          <h4>Bilingual Verified Memory</h4>
          <p className="muted-copy">
            Cross-lingual <code>bge-m3</code> retrieval with English pivot fallback checks agronomist-verified answers before KCC archives.
          </p>
        </article>

        <article className="card pillar-card">
          <span className="eyebrow-dark">02 · CIBRC Compliance</span>
          <h4>Banned Chemical & Dosage Guard</h4>
          <p className="muted-copy">
            Filters prohibited formulations automatically and verifies numeric dosages survive Indic localization intact.
          </p>
        </article>

        <article className="card pillar-card">
          <span className="eyebrow-dark">03 · Field Readiness</span>
          <h4>12-Hour Spray Weather</h4>
          <p className="muted-copy">
            Enable GPS above to check live Open-Meteo rain and wind windows before mixing or spraying.
          </p>
        </article>
      </div>
    </div>
  );
}
