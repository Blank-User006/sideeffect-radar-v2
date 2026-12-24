import { useState } from "react";
import { checkReviewerKey, setReviewerKey } from "../api.js";
import { IconArrowRight, IconShield } from "../icons.jsx";

export default function ReviewerLogin({ navigate }) {
  const [passcode, setPasscode] = useState("");
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    const key = passcode.trim();
    if (!key) return;
    setChecking(true);
    setError("");
    try {
      const ok = await checkReviewerKey(key);
      if (ok) {
        setReviewerKey(key);
        navigate("/");
      } else {
        setError("That passcode is not correct.");
      }
    } catch (err) {
      setError(err.message || "Could not check the passcode. Is the server running?");
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="page-container">
      <div className="report-wrap">
        <div className="top-header" style={{ marginBottom: 18 }}>
          <div>
            <h1>Reviewer login</h1>
            <p className="header-subtitle">
              The dashboard, alerts and review queue are only for drug-safety reviewers.
            </p>
          </div>
        </div>

        <div className="card">
          <div className="privacy-note" style={{ marginBottom: 16 }}>
            <IconShield size={16} />
            <span>
              Reports can contain personal words, and spike alerts need expert review before
              anyone acts on them. That is why this view is locked.
            </span>
          </div>

          <form onSubmit={handleSubmit}>
            <div className="form-field">
              <label htmlFor="reviewer-passcode" className="form-label">
                <span>Reviewer passcode</span>
              </label>
              <input
                id="reviewer-passcode"
                type="password"
                className="text-input"
                autoComplete="current-password"
                value={passcode}
                onChange={(e) => setPasscode(e.target.value)}
                maxLength={200}
              />
            </div>

            {error && <div className="error-banner">{error}</div>}

            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
              <button type="submit" className="btn-primary" disabled={checking || !passcode.trim()}>
                {checking ? "Checking..." : "Open dashboard"}
                <IconArrowRight size={15} />
              </button>
              <button type="button" className="btn-secondary" onClick={() => navigate("/report")}>
                Report a side effect instead
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
