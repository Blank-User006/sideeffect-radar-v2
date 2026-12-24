import { useState } from "react";
import { submitReport } from "../api.js";
import {
  IconArrowRight,
  IconCheck,
  IconPill,
  IconQr,
  IconShield,
} from "../icons.jsx";

const MEDICINE_SUGGESTIONS = [
  "Don't know",
  "Dolo 650",
  "Paracetamol",
  "Telma",
  "Telmisartan",
  "Metformin",
  "Glycomet",
  "Azithromycin",
  "Amoxicillin",
  "Cetirizine",
  "Levocetirizine",
  "Pantoprazole",
  "Antacid",
  "Ibuprofen",
  "ORS",
  "Iron supplement",
  "Calcium supplement",
  "Vitamin D tablet",
  "Cough syrup",
  "Cold and flu tablet",
];

const EXAMPLES = [
  {
    label: "Metformin stomach upset",
    medicine: "Don't know",
    text: "metformin lene ke baad pet kharab rehta hai",
  },
  {
    label: "Dolo + dizziness",
    medicine: "Dolo 650",
    text: "Dolo lene ke baad chakkar aa raha tha",
  },
  {
    label: "Negation example",
    medicine: "Don't know",
    text: "chakkar nahi aaya bas sar dard hua",
  },
  {
    label: "No side effect",
    medicine: "Don't know",
    text: "koi side effect nahi hua",
  },
  {
    label: "Telma skin itching",
    medicine: "Telma",
    text: "telma lene se skin pe khujlii ho rahi hai",
  },
  {
    label: "BP tablet nausea",
    medicine: "Don't know",
    text: "bp ki dawai se ji michla raha",
  },
];

const SOURCE_LABELS = {
  field: "from medicine field",
  text: "detected in your text",
  not_in_list: "not in our medicine list yet",
  unknown: "not identified",
};

export default function Report({ sourceChannel = "web", navigate, isReviewer = false }) {
  const [consent, setConsent] = useState(false);
  const [medicine, setMedicine] = useState("Don't know");
  const [text, setText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const trimmedLen = text.trim().length;
  const canSubmit = consent && trimmedLen >= 8 && !submitting;

  const handleExample = (ex) => {
    setMedicine(ex.medicine);
    setText(ex.text);
    setError("");
    setResult(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!consent) {
      setError("Please confirm you are 18 or older and agree to anonymous reporting.");
      return;
    }
    if (trimmedLen < 8) {
      setError("Please describe what happened in at least 8 characters.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await submitReport({
        consent: true,
        medicine: medicine.trim() || "Don't know",
        text: text.trim(),
        channel: sourceChannel,
      });
      setResult(res.report);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="page-container">
      <div className="report-wrap">
        <div className="top-header" style={{ marginBottom: 18 }}>
          <div>
            <h1>Report a side effect</h1>
            <p className="header-subtitle">
              Write in Hinglish or English, in your own words.
            </p>
          </div>
          {sourceChannel === "qr" && (
            <span className="qr-badge">
              <IconQr size={14} />
              Source: QR code
            </span>
          )}
          {sourceChannel === "google_form" && (
            <span className="qr-badge">Source: Google Form</span>
          )}
        </div>

        <div className="card">
          <div className="privacy-note">
            <IconShield size={16} />
            <span>
              Anonymous. Not medical advice. Please do not type names, phone numbers,
              emails, or addresses.
            </span>
          </div>

          <div className="examples-wrap">
            <div className="examples-label">Try an example (fills the form):</div>
            <div className="examples-grid">
              {EXAMPLES.map((ex) => (
                <button
                  type="button"
                  key={ex.label}
                  className="example-btn"
                  onClick={() => handleExample(ex)}
                >
                  {ex.label}
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={handleSubmit}>
            <div className="form-field">
              <label htmlFor="medicine-input" className="form-label">
                <span>Name of the medicine</span>
                <span className="form-hint">“Don&apos;t know” is allowed</span>
              </label>
              <input
                id="medicine-input"
                type="text"
                list="medicine-options"
                className="text-input"
                value={medicine}
                onChange={(e) => setMedicine(e.target.value)}
                placeholder="e.g. Dolo 650, Telma, Metformin, or Don't know"
                maxLength={120}
              />
              <datalist id="medicine-options">
                {MEDICINE_SUGGESTIONS.map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>
            </div>

            <div className="form-field">
              <label htmlFor="report-text" className="form-label">
                <span>What happened after taking the medicine?</span>
                <span className="form-hint">{trimmedLen} / min 8 chars</span>
              </label>
              <textarea
                id="report-text"
                className="text-area"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Example: dolo lene ke baad thoda chakkar aa raha tha"
                maxLength={2000}
              />
            </div>

            <label className="consent-box">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              <span>
                I confirm that I am <strong>18 or older</strong>, and I agree that my
                anonymous report may be stored and used to spot patterns for drug-safety
                review.
              </span>
            </label>

            {error && <div className="error-banner">{error}</div>}

            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
              <button type="submit" className="btn-primary" disabled={!canSubmit}>
                {submitting ? "Analysing & saving..." : "Submit anonymous report"}
                <IconArrowRight size={15} />
              </button>
              {isReviewer && (
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => navigate("/")}
                >
                  Back to dashboard
                </button>
              )}
            </div>
          </form>
        </div>

        {/* Result Card */}
        {result && (
          <section className="card result-card" aria-live="polite">
            <div className="card-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <div className="alert-icon-box calm" style={{ width: 38, height: 38 }}>
                  <IconCheck size={18} />
                </div>
                <div>
                  <h2 className="card-title">Report analysed &amp; saved</h2>
                  <p className="card-subtitle">
                    Channel: {result.channel}
                    {result.is_duplicate ? " · Saved as Duplicate (excluded from counts)" : ""}
                  </p>
                  <p className="card-subtitle">
                    Read by: {result.extractor === "dictionary+muril" ? "dictionary + MuRIL" : "dictionary"}
                  </p>
                </div>
              </div>
              {result.is_duplicate && <span className="tag tag-duplicate">Duplicate</span>}
            </div>

            <div className="result-grid">
              <div className="result-row">
                <div className="result-label">Medicine to standard drug name</div>
                <div className="result-value" style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <IconPill size={16} />
                  <span>{result.medicine_raw}</span>
                  <span style={{ color: "var(--text-muted)", fontWeight: 500 }}>-&gt;</span>
                  <span style={{ color: "var(--sage-dark)" }}>{result.medicine_standard}</span>
                  <span className="tag tag-channel">
                    {SOURCE_LABELS[result.medicine_source] || result.medicine_source}
                  </span>
                </div>
              </div>

              <div className="result-row">
                <div className="result-label">Recognised side effects</div>
                {result.effects && result.effects.length > 0 ? (
                  <div className="effect-match-list">
                    {result.effects.map((eff, i) => (
                      <div key={`${eff.term}-${i}`} className="effect-match-item">
                        <strong>
                          {eff.term}
                          {eff.found_by === "muril" && (
                            <span className="card-subtitle" style={{ fontWeight: 400, fontStyle: "normal" }}>
                              {" "}(MuRIL)
                            </span>
                          )}
                        </strong>
                        {eff.matched_text ? (
                          <span>Your words: &ldquo;{eff.matched_text}&rdquo;</span>
                        ) : (
                          <span>
                            {eff.confidence !== undefined
                              ? `Confidence: ${eff.confidence.toFixed(2)}`
                              : ""}
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                ) : result.no_reaction ? (
                  <div style={{ marginTop: 4 }}>
                    <span className="tag tag-none">No reaction reported</span>
                  </div>
                ) : (
                  <p className="card-subtitle" style={{ marginTop: 4 }}>
                    No dictionary side-effect term matched yet. Your report is still saved for
                    human review.
                  </p>
                )}
              </div>

              {result.negated_effects && result.negated_effects.length > 0 && (
                <div className="result-row">
                  <div className="result-label">Excluded because negated</div>
                  <div className="tag-row" style={{ marginTop: 6 }}>
                    {result.negated_effects.map((neg, i) => (
                      <span key={`${neg.term}-${i}`} className="tag tag-negated">
                        {neg.term} (&ldquo;{neg.matched_text}&rdquo;)
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <p className="alert-disclaimer">
              Anonymous. This tool flags patterns for human experts and does not diagnose or
              give medical advice. If you feel seriously unwell, contact a doctor.
            </p>
          </section>
        )}
      </div>
    </div>
  );
}
