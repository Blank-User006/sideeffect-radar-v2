import { useCallback, useEffect, useMemo, useState } from "react";
import {
  getChannels,
  getDailyStats,
  getMedicines,
  getMonthlyStats,
  getReports,
  getReviewQueue,
  getSummary,
} from "../api.js";
import PhotoViewer from "./PhotoViewer.jsx";
import {
  IconAlert,
  IconArrowRight,
  IconCalendar,
  IconCheck,
  IconChevronLeft,
  IconChevronRight,
  IconClock,
  IconClose,
  IconRefresh,
  IconShield,
  IconWarning,
  RadarIllustration,
} from "../icons.jsx";

const WEEKDAYS = ["S", "M", "T", "W", "T", "F", "S"];
const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];
const MONTH_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function formatMonthLabel(ym) {
  const [y, m] = ym.split("-").map(Number);
  if (!y || !m) return ym;
  return `${MONTH_SHORT[m - 1]} ${String(y).slice(2)}`;
}

function formatMonthLong(ym) {
  const [y, m] = ym.split("-").map(Number);
  if (!y || !m) return ym;
  return `${MONTH_NAMES[m - 1]} ${y}`;
}

function shiftMonth(ym, delta) {
  const [y, m] = ym.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + delta, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

function formatDateTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getTodayLabel() {
  return new Date().toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

function getTodayMonthKey() {
  const now = new Date();
  return `${now.getUTCFullYear()}-${String(now.getUTCMonth() + 1).padStart(2, "0")}`;
}

function getTodayIsoDate() {
  const now = new Date();
  return `${now.getUTCFullYear()}-${String(now.getUTCMonth() + 1).padStart(2, "0")}-${String(
    now.getUTCDate()
  ).padStart(2, "0")}`;
}

function buildCalendarCells(ym, countMap) {
  const [y, m] = ym.split("-").map(Number);
  const firstDow = new Date(Date.UTC(y, m - 1, 1)).getUTCDay();
  const daysInMonth = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const cells = [];
  for (let i = 0; i < firstDow; i += 1) {
    cells.push({ empty: true, key: `empty-${i}` });
  }
  for (let day = 1; day <= daysInMonth; day += 1) {
    const iso = `${ym}-${String(day).padStart(2, "0")}`;
    cells.push({
      empty: false,
      key: iso,
      day,
      iso,
      count: countMap[iso] || 0,
    });
  }
  return cells;
}

export default function Dashboard({ navigate, onSummary }) {
  const [summary, setSummary] = useState(null);
  const [channels, setChannels] = useState([]);
  const [medicines, setMedicines] = useState([]);
  const [monthly, setMonthly] = useState([]);
  const [dailyForChart, setDailyForChart] = useState([]);
  const [dailyForCalendar, setDailyForCalendar] = useState([]);
  const [reports, setReports] = useState([]);

  const [chartMode, setChartMode] = useState("monthly"); // "monthly" | "daily"
  const [selectedMedicine, setSelectedMedicine] = useState("");
  const [selectedMonth, setSelectedMonth] = useState(() => getTodayMonthKey());
  const [selectedDate, setSelectedDate] = useState("");

  const [reviewKind, setReviewKind] = useState("effect"); // "effect" | "medicine"
  const [photoReport, setPhotoReport] = useState(null); // report whose photos are open
  const [reviewQueue, setReviewQueue] = useState({ count: 0, items: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadCore = useCallback(async () => {
    setError("");
    try {
      const [sum, ch, meds] = await Promise.all([
        getSummary(),
        getChannels(),
        getMedicines(),
      ]);
      setSummary(sum);
      setChannels(ch.items || []);
      setMedicines(meds.items || []);
      if (onSummary) onSummary(sum.alert_count || 0);
    } catch (err) {
      setError(`Could not reach backend API: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, [onSummary]);

  const loadChart = useCallback(async () => {
    try {
      const [mRes, dRes] = await Promise.all([
        getMonthlyStats(selectedMedicine),
        getDailyStats({ month: selectedMonth, medicine: selectedMedicine }),
      ]);
      setMonthly(mRes.items || []);
      setDailyForChart(dRes.items || []);
    } catch (err) {
      setError(`Could not load chart data: ${err.message}`);
    }
  }, [selectedMedicine, selectedMonth]);

  const loadCalendar = useCallback(async () => {
    try {
      const res = await getDailyStats({ month: selectedMonth });
      setDailyForCalendar(res.items || []);
    } catch {
      // handled silently if core already reports error
    }
  }, [selectedMonth]);

  const loadFeed = useCallback(async () => {
    try {
      const res = await getReports({
        limit: selectedDate ? 100 : 12,
        date: selectedDate,
        medicine: selectedMedicine,
      });
      setReports(res.items || []);
    } catch (err) {
      setError(`Could not load reports feed: ${err.message}`);
    }
  }, [selectedDate, selectedMedicine]);

  const loadReview = useCallback(async () => {
    try {
      const res = await getReviewQueue(reviewKind, 15);
      setReviewQueue({ count: res.count || 0, items: res.items || [] });
    } catch {
      // core error message already covers a backend outage
    }
  }, [reviewKind]);

  useEffect(() => {
    loadCore();
  }, [loadCore]);

  useEffect(() => {
    loadReview();
  }, [loadReview]);

  useEffect(() => {
    loadChart();
  }, [loadChart]);

  useEffect(() => {
    loadCalendar();
  }, [loadCalendar]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  const handleRefresh = () => {
    loadCore();
    loadChart();
    loadCalendar();
    loadFeed();
    loadReview();
  };

  const calendarCountMap = useMemo(() => {
    const map = {};
    for (const item of dailyForCalendar) {
      map[item.date] = item.count;
    }
    return map;
  }, [dailyForCalendar]);

  const calendarCells = useMemo(
    () => buildCalendarCells(selectedMonth, calendarCountMap),
    [selectedMonth, calendarCountMap]
  );

  const monthOptions = useMemo(() => {
    const set = new Set(monthly.map((m) => m.month));
    set.add(selectedMonth);
    set.add(getTodayMonthKey());
    return Array.from(set).sort();
  }, [monthly, selectedMonth]);

  // Chart series derived directly from API responses
  const chartData = useMemo(() => {
    if (chartMode === "monthly") {
      return monthly.map((m) => ({
        key: m.month,
        label: formatMonthLabel(m.month),
        value: m.count,
        isSelected: m.month === selectedMonth,
      }));
    }
    const [y, m] = selectedMonth.split("-").map(Number);
    const daysInMonth = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const map = {};
    for (const d of dailyForChart) map[d.date] = d.count;
    const rows = [];
    for (let day = 1; day <= daysInMonth; day += 1) {
      const iso = `${selectedMonth}-${String(day).padStart(2, "0")}`;
      rows.push({
        key: iso,
        label: day % 5 === 0 || day === 1 ? String(day) : "",
        value: map[iso] || 0,
        isSelected: iso === selectedDate,
        title: `${iso}: ${map[iso] || 0} reports`,
      });
    }
    return rows;
  }, [chartMode, monthly, dailyForChart, selectedMonth, selectedDate]);

  const chartMax = useMemo(
    () => Math.max(1, ...chartData.map((d) => d.value)),
    [chartData]
  );

  const chartTotal = useMemo(
    () => chartData.reduce((acc, d) => acc + d.value, 0),
    [chartData]
  );

  const topAlert = summary?.top_alert || null;
  const recognisedPct = summary ? summary.recognised_effect_pct : 0;
  const ringRadius = 50;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const ringOffset = ringCircumference * (1 - recognisedPct / 100);
  const totalChannelsCount = Math.max(
    1,
    channels.reduce((acc, c) => acc + c.count, 0)
  );
  const todayIso = getTodayIsoDate();

  return (
    <div className="dashboard-layout">
      {/* Left Sage Welcome / Action Panel */}
      <section className="sage-column" aria-label="Report side effect">
        <div className="welcome-card">
          <div className="avatar-circle" aria-hidden="true">
            <IconShield size={28} />
          </div>
          <h2>Report a side effect</h2>
          <p>
            Describe a medicine reaction in your own Hinglish words. Anonymous and
            reviewed by humans.
          </p>
          <button
            type="button"
            className="btn-primary"
            onClick={() => navigate("/report")}
          >
            Submit a report
            <IconArrowRight size={15} />
          </button>
        </div>

        <RadarIllustration />

        <div className="mini-stat-stack">
          <div className="mini-stat">
            <span>Counted reports</span>
            <strong>{summary ? summary.total_reports : "—"}</strong>
          </div>
          <div className="mini-stat">
            <span>Duplicates skipped</span>
            <strong>{summary ? summary.duplicate_count : "—"}</strong>
          </div>
          <div className="mini-stat">
            <span>Active spike alerts</span>
            <strong className={summary?.alert_count ? "is-orange" : ""}>
              {summary ? summary.alert_count : "—"}
            </strong>
          </div>
        </div>
      </section>

      {/* Center Column */}
      <section className="center-column">
        <header className="top-header">
          <div>
            <h1>Hi, Reviewer</h1>
            <p className="header-subtitle">{getTodayLabel()}</p>
          </div>
          <div className="header-actions">
            <span className="chip-neutral">
              <IconShield size={14} />
              Not medical advice
            </span>
            <button
              type="button"
              className="icon-circle-btn"
              onClick={handleRefresh}
              title="Refresh data"
              aria-label="Refresh dashboard"
            >
              <IconRefresh size={16} />
            </button>
            <button
              type="button"
              className="icon-circle-btn"
              onClick={() => navigate("/alerts")}
              title="View spike alerts"
              aria-label="View spike alerts"
            >
              <IconAlert size={17} />
              {summary?.alert_count > 0 && (
                <span className="icon-circle-badge">{summary.alert_count}</span>
              )}
            </button>
          </div>
        </header>

        {error && <div className="error-banner">{error}</div>}

        {summary?.has_synthetic && (
          <div className="synthetic-banner" role="status">
            <span className="synthetic-pill">Synthetic Demo</span>
            <span>
              Showing synthetic demo data ({summary.synthetic_count} synthetic rows,
              including a 24h demo spike). Do not treat as real patient safety data.
            </span>
          </div>
        )}

        {/* Top Spike Alert Card */}
        <article className={`card ${topAlert ? "alert-card" : "alert-card-calm"}`}>
          <div className="card-header">
            <div>
              <h2 className="card-title">Top spike alert</h2>
              <p className="card-subtitle">
                Rule: 3+ reports in 24h and &gt; 2x previous 14-day daily average
              </p>
            </div>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => navigate("/alerts")}
            >
              View all alerts
              <IconArrowRight size={14} />
            </button>
          </div>

          {topAlert ? (
            <>
              <div className="alert-body">
                <div className="alert-main">
                  <div className="alert-icon-box">
                    <IconWarning size={22} />
                  </div>
                  <div>
                    <div className="alert-kicker">Pattern flagged for human review</div>
                    <div className="alert-headline">
                      {topAlert.medicine} — {topAlert.effect}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-orange"
                  onClick={() => {
                    setSelectedMedicine(topAlert.medicine);
                    setSelectedDate("");
                  }}
                >
                  Filter medicine
                </button>
              </div>
              <div className="alert-metrics">
                <span className="metric-pill orange">
                  <strong>{topAlert.count_24h}</strong> reports in last 24h
                </span>
                <span className="metric-pill">
                  Usual: <strong>{topAlert.avg_daily_prev_14d}/day</strong> (prev 14d:{" "}
                  {topAlert.count_prev_14d})
                </span>
                <span className="metric-pill">
                  Change:{" "}
                  <strong>
                    {topAlert.ratio !== null ? `${topAlert.ratio}x` : "New pattern"}
                  </strong>
                </span>
              </div>
              <p className="alert-disclaimer">
                Flags statistical patterns for human experts only. This tool never says a
                medicine is unsafe. Not medical advice.
              </p>
            </>
          ) : (
            <div className="alert-main">
              <div className="alert-icon-box calm">
                <IconCheck size={20} />
              </div>
              <div>
                <div className="alert-headline">No spike alerts right now</div>
                <p className="alert-disclaimer" style={{ marginTop: 4 }}>
                  No medicine and side-effect pair crossed the 24h threshold.
                </p>
              </div>
            </div>
          )}
        </article>

        {/* Chart + Progress Ring Row */}
        <div className="analytics-grid">
          <article className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">
                  {chartMode === "monthly" ? "Reports per month" : "Reports per day"}
                </h2>
                <p className="card-subtitle">
                  {selectedMedicine || "All medicines"} ·{" "}
                  {chartMode === "monthly" ? "All months" : formatMonthLong(selectedMonth)}
                </p>
              </div>

              <div className="chart-controls">
                <div className="seg-toggle" role="tablist" aria-label="Chart granularity">
                  <button
                    type="button"
                    className={chartMode === "monthly" ? "active" : ""}
                    onClick={() => setChartMode("monthly")}
                  >
                    Month
                  </button>
                  <button
                    type="button"
                    className={chartMode === "daily" ? "active" : ""}
                    onClick={() => setChartMode("daily")}
                  >
                    Day
                  </button>
                </div>

                <select
                  aria-label="Filter month"
                  className="select-pill"
                  value={selectedMonth}
                  onChange={(e) => {
                    setSelectedMonth(e.target.value);
                    setSelectedDate("");
                  }}
                >
                  {monthOptions.map((ym) => (
                    <option key={ym} value={ym}>
                      {formatMonthLong(ym)}
                    </option>
                  ))}
                </select>

                <select
                  aria-label="Filter medicine"
                  className="select-pill"
                  value={selectedMedicine}
                  onChange={(e) => setSelectedMedicine(e.target.value)}
                >
                  <option value="">All medicines</option>
                  {medicines.map((m) => (
                    <option key={m.medicine} value={m.medicine}>
                      {m.medicine} ({m.report_count})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {chartData.length === 0 ? (
              <div className="empty-state">
                {loading ? "Loading chart..." : "No reports match this filter."}
              </div>
            ) : (
              <div className="bar-chart" role="img" aria-label="Report volume bar chart">
                {chartData.map((d) => {
                  const pct = Math.max(d.value > 0 ? 8 : 3, (d.value / chartMax) * 100);
                  const isPeak = d.value === chartMax && d.value > 0;
                  return (
                    <button
                      type="button"
                      key={d.key}
                      className={`bar-col ${chartMode === "daily" ? "compact" : ""}`}
                      title={d.title || `${d.label}: ${d.value} reports`}
                      onClick={() => {
                        if (chartMode === "monthly") {
                          setSelectedMonth(d.key);
                          setChartMode("daily");
                        } else if (d.value > 0) {
                          setSelectedDate((prev) => (prev === d.key ? "" : d.key));
                        }
                      }}
                    >
                      {chartMode === "monthly" && <span className="bar-val">{d.value}</span>}
                      <div className="bar-track">
                        <div
                          className={`bar-fill ${d.isSelected ? "selected" : isPeak ? "peak" : ""}`}
                          style={{ height: `${pct}%` }}
                        />
                      </div>
                      <span className="bar-label">{d.label}</span>
                    </button>
                  );
                })}
              </div>
            )}

            <div className="chart-summary-row">
              <span>
                Total shown (non-duplicate): <strong>{chartTotal}</strong>
              </span>
              {selectedMedicine && (
                <button
                  type="button"
                  className="filter-chip"
                  onClick={() => setSelectedMedicine("")}
                >
                  {selectedMedicine}
                  <IconClose size={11} />
                </button>
              )}
            </div>
          </article>

          {/* Real Recognition Rate Progress Ring */}
          <article className="card ring-card">
            <div>
              <h2 className="card-title">Side effects recognised</h2>
              <p>% of non-duplicate reports where a side effect was recognised</p>
            </div>

            <div className="ring-wrap">
              <svg width="128" height="128" viewBox="0 0 128 128" aria-hidden="true">
                <circle
                  cx="64"
                  cy="64"
                  r={ringRadius}
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth="12"
                />
                <circle
                  cx="64"
                  cy="64"
                  r={ringRadius}
                  fill="none"
                  stroke="#85B46A"
                  strokeWidth="12"
                  strokeLinecap="round"
                  strokeDasharray={ringCircumference}
                  strokeDashoffset={ringOffset}
                  transform="rotate(-90 64 64)"
                  style={{ transition: "stroke-dashoffset 0.5s ease" }}
                />
              </svg>
              <div className="ring-center">
                <span className="ring-pct">{summary ? `${recognisedPct}%` : "—"}</span>
                <span className="ring-ratio">
                  {summary ? `${summary.with_effect_count} / ${summary.total_reports}` : ""}
                </span>
              </div>
            </div>

            <div className="ring-breakdown">
              <div>
                <strong>{summary ? summary.no_reaction_count : "—"}</strong>
                No reaction
              </div>
              <div>
                <strong>{summary ? summary.unrecognised_count : "—"}</strong>
                Unrecognised
              </div>
            </div>
          </article>
        </div>
      </section>

      {/* Right Column: Calendar + Feed + Channels */}
      <aside className="right-column" aria-label="Calendar and latest reports">
        {/* Calendar */}
        <div className="card calendar-card">
          <div className="cal-head">
            <span className="cal-month" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <IconCalendar size={15} />
              {formatMonthLong(selectedMonth)}
            </span>
            <div className="cal-nav">
              <button
                type="button"
                aria-label="Previous month"
                onClick={() => {
                  setSelectedMonth((m) => shiftMonth(m, -1));
                  setSelectedDate("");
                }}
              >
                <IconChevronLeft size={14} />
              </button>
              <button
                type="button"
                aria-label="Next month"
                onClick={() => {
                  setSelectedMonth((m) => shiftMonth(m, 1));
                  setSelectedDate("");
                }}
              >
                <IconChevronRight size={14} />
              </button>
            </div>
          </div>

          <div className="cal-weekdays">
            {WEEKDAYS.map((w, i) => (
              <span key={`${w}-${i}`}>{w}</span>
            ))}
          </div>

          <div className="cal-grid">
            {calendarCells.map((cell) => {
              if (cell.empty) {
                return <div key={cell.key} className="cal-day empty" />;
              }
              const isSelected = selectedDate === cell.iso;
              const isToday = cell.iso === todayIso;
              return (
                <button
                  type="button"
                  key={cell.key}
                  className={`cal-day ${cell.count > 0 ? "has-data" : ""} ${
                    isToday ? "is-today" : ""
                  } ${isSelected ? "selected" : ""}`}
                  title={`${cell.iso}: ${cell.count} reports`}
                  onClick={() =>
                    setSelectedDate((prev) => (prev === cell.iso ? "" : cell.iso))
                  }
                >
                  <span className="cal-num">{cell.day}</span>
                  {cell.count > 0 && <span className="cal-cnt">{cell.count}</span>}
                </button>
              );
            })}
          </div>
        </div>

        {/* Latest Reports Feed */}
        <div className="card feed-card">
          <div className="card-header" style={{ marginBottom: 10 }}>
            <div>
              <h2 className="card-title">Latest reports</h2>
              <p className="card-subtitle">
                {selectedDate ? `Filtered: ${selectedDate}` : "Most recent submissions"}
              </p>
            </div>
            {selectedDate && (
              <button
                type="button"
                className="filter-chip"
                onClick={() => setSelectedDate("")}
              >
                Clear day
                <IconClose size={11} />
              </button>
            )}
          </div>

          {reports.length === 0 ? (
            <div className="empty-state">
              {loading ? "Loading reports..." : "No reports found for this selection."}
            </div>
          ) : (
            <div className="feed-list">
              {reports.map((r) => (
                <div
                  key={r.id}
                  className={`feed-item ${r.is_duplicate ? "is-duplicate" : ""}`}
                >
                  <div className="feed-top">
                    <span className="feed-med">{r.medicine_standard}</span>
                    <span className="feed-time" style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
                      <IconClock size={11} />
                      {formatDateTime(r.created_at)}
                    </span>
                  </div>
                  <p className="feed-text">{r.text_raw}</p>
                  <div className="tag-row">
                    {r.effects && r.effects.length > 0 ? (
                      r.effects.map((e, i) => (
                        <span key={`${r.id}-${e.term}-${i}`} className="tag tag-effect">
                          {e.term}
                        </span>
                      ))
                    ) : r.no_reaction ? (
                      <span className="tag tag-none">No reaction</span>
                    ) : (
                      <span className="tag tag-none">Unrecognised</span>
                    )}
                    <span
                      className={`tag tag-channel ${r.channel === "synthetic" ? "synthetic" : ""}`}
                    >
                      {r.channel}
                    </span>
                    {r.is_duplicate && <span className="tag tag-duplicate">Duplicate</span>}
                    {r.photo_count > 0 && (
                      <button type="button" className="tag tag-photo" onClick={() => setPhotoReport(r)}>
                        {r.photo_count} {r.photo_count === 1 ? "photo" : "photos"}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Reports by Channel */}
        <div className="card feed-card">
          <h2 className="card-title" style={{ marginBottom: 12 }}>
            Reports by channel
          </h2>
          <div className="channel-list">
            {channels.map((ch) => {
              const pct = (ch.count / totalChannelsCount) * 100;
              return (
                <div key={ch.channel} className="channel-row">
                  <div className="channel-meta">
                    <span>{ch.channel}</span>
                    <strong>{ch.count}</strong>
                  </div>
                  <div className="channel-track">
                    <div
                      className={`channel-fill ${ch.channel === "synthetic" ? "synthetic" : ""}`}
                      style={{ width: `${ch.count > 0 ? Math.max(4, pct) : 0}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Review queue: reports the system could not fully read */}
        <div className="card feed-card review-card">
          <div className="card-header" style={{ marginBottom: 10 }}>
            <div>
              <h2 className="card-title">Needs review</h2>
              <p className="card-subtitle">
                Reports we could not fully read. Add their words or medicines to the dictionary.
              </p>
            </div>
          </div>

          <div className="review-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={reviewKind === "effect"}
              className={`filter-chip ${reviewKind === "effect" ? "active" : ""}`}
              onClick={() => setReviewKind("effect")}
            >
              Side effect not read
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={reviewKind === "medicine"}
              className={`filter-chip ${reviewKind === "medicine" ? "active" : ""}`}
              onClick={() => setReviewKind("medicine")}
            >
              Medicine not in list
            </button>
          </div>

          <p className="card-subtitle" style={{ margin: "8px 0" }}>
            {reviewQueue.count} {reviewQueue.count === 1 ? "report" : "reports"}
          </p>

          {reviewQueue.items.length === 0 ? (
            <div className="empty-state">Nothing to review right now.</div>
          ) : (
            <div className="feed-list">
              {reviewQueue.items.map((r) => (
                <div key={`review-${r.id}`} className="feed-item">
                  <div className="feed-top">
                    <span className="feed-med">
                      {reviewKind === "medicine" ? r.medicine_raw : r.medicine_standard}
                    </span>
                    <span className="feed-time" style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
                      <IconClock size={11} />
                      {formatDateTime(r.created_at)}
                    </span>
                  </div>
                  <p className="feed-text">{r.text_raw}</p>
                  <div className="tag-row">
                    {reviewKind === "medicine" ? (
                      (r.effects || []).map((e, i) => (
                        <span key={`rv-${r.id}-${e.term}-${i}`} className="tag tag-effect">
                          {e.term}
                        </span>
                      ))
                    ) : (
                      <span className="tag tag-none">Unrecognised</span>
                    )}
                    <span className={`tag tag-channel ${r.channel === "synthetic" ? "synthetic" : ""}`}>
                      {r.channel}
                    </span>
                    {r.photo_count > 0 && (
                      <button type="button" className="tag tag-photo" onClick={() => setPhotoReport(r)}>
                        {r.photo_count} {r.photo_count === 1 ? "photo" : "photos"}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </aside>
      {photoReport && <PhotoViewer report={photoReport} onClose={() => setPhotoReport(null)} />}
    </div>
  );
}
