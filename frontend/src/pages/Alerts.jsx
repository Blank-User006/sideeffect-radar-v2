import { useEffect, useState } from "react";
import { getAlerts, getEffects, getMedicines, getSummary } from "../api.js";
import { IconArrowRight, IconCheck, IconWarning } from "../icons.jsx";

export default function Alerts({ navigate }) {
  const [alerts, setAlerts] = useState([]);
  const [rule, setRule] = useState("");
  const [effects, setEffects] = useState([]);
  const [medicines, setMedicines] = useState([]);
  const [selectedMedicine, setSelectedMedicine] = useState("");
  const [hasSynthetic, setHasSynthetic] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([getAlerts(), getMedicines(), getSummary()])
      .then(([aRes, mRes, sRes]) => {
        setAlerts(aRes.items || []);
        setRule(aRes.rule || "");
        setMedicines(mRes.items || []);
        setHasSynthetic(Boolean(sRes.has_synthetic));
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    getEffects(selectedMedicine)
      .then((res) => setEffects(res.items || []))
      .catch((err) => setError(err.message));
  }, [selectedMedicine]);

  return (
    <div className="page-container">
      <div className="top-header" style={{ marginBottom: 18 }}>
        <div>
          <h1>Spike alerts &amp; 30-day patterns</h1>
          <p className="header-subtitle">
            {rule || ">= 3 reports in 24h and > 2x daily average of previous 14 days"}
          </p>
        </div>
        <button type="button" className="btn-secondary" onClick={() => navigate("/report")}>
          Report a side effect
          <IconArrowRight size={14} />
        </button>
      </div>

      {hasSynthetic && (
        <div className="synthetic-banner">
          <span className="synthetic-pill">Synthetic Demo</span>
          <span>
            Includes synthetic demo data and a 24h synthetic spike for demonstration only.
          </span>
        </div>
      )}

      {error && <div className="error-banner">{error}</div>}

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <h2 className="card-title">Active spike alerts ({alerts.length})</h2>
        </div>

        {alerts.length === 0 ? (
          <div className="alert-main">
            <div className="alert-icon-box calm">
              <IconCheck size={20} />
            </div>
            <div>
              <strong>No active alerts</strong>
              <p className="card-subtitle">No medicine-effect pair exceeded the threshold.</p>
            </div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {alerts.map((a) => (
              <div
                key={`${a.medicine}-${a.effect}`}
                className="alert-card"
                style={{ borderRadius: 14, padding: 16 }}
              >
                <div className="alert-main">
                  <div className="alert-icon-box">
                    <IconWarning size={20} />
                  </div>
                  <div>
                    <div className="alert-kicker">Flagged for human expert review</div>
                    <div className="alert-headline">
                      {a.medicine} — {a.effect}
                    </div>
                  </div>
                </div>
                <div className="alert-metrics">
                  <span className="metric-pill orange">
                    <strong>{a.count_24h}</strong> in last 24h
                  </span>
                  <span className="metric-pill">
                    Prev 14d total: <strong>{a.count_prev_14d}</strong>
                  </span>
                  <span className="metric-pill">
                    Daily avg: <strong>{a.avg_daily_prev_14d}/day</strong>
                  </span>
                  <span className="metric-pill">
                    Ratio: <strong>{a.ratio !== null ? `${a.ratio}x` : "New"}</strong>
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
        <p className="alert-disclaimer">
          Patterns are statistical signals for human reviewers. This tool never states that a
          medicine is unsafe. Not medical advice.
        </p>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Side-effect counts per medicine (last 30 days)</h2>
            <p className="card-subtitle">
              Showing {Math.min(effects.length, 40)} of {effects.length} medicine-effect pairs
              (non-duplicate)
            </p>
          </div>
          <select
            aria-label="Filter medicine"
            className="select-pill"
            value={selectedMedicine}
            onChange={(e) => setSelectedMedicine(e.target.value)}
          >
            <option value="">All medicines</option>
            {medicines.map((m) => (
              <option key={m.medicine} value={m.medicine}>
                {m.medicine}
              </option>
            ))}
          </select>
        </div>

        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Medicine (standard)</th>
                <th>Side effect</th>
                <th>Count (30d)</th>
              </tr>
            </thead>
            <tbody>
              {effects.slice(0, 40).map((row) => (
                <tr key={`${row.medicine}-${row.effect}`}>
                  <td>
                    <strong>{row.medicine}</strong>
                  </td>
                  <td>{row.effect}</td>
                  <td>
                    <span className="count-badge">{row.count_30d}</span>
                  </td>
                </tr>
              ))}
              {effects.length === 0 && (
                <tr>
                  <td colSpan={3} className="empty-state">
                    No side effects recorded in the last 30 days for this filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
