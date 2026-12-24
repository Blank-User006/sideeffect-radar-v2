const DEVICE_KEY = "sideeffect_radar_anon_device_id";

function getAnonDeviceId() {
  try {
    let existing = window.localStorage.getItem(DEVICE_KEY);
    if (!existing) {
      const bytes = new Uint8Array(12);
      window.crypto.getRandomValues(bytes);
      existing = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
      window.localStorage.setItem(DEVICE_KEY, existing);
    }
    return existing;
  } catch {
    return "";
  }
}

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const msg =
      (data && data.detail && (Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail)) ||
      `Request failed (${res.status})`;
    const err = new Error(typeof msg === "string" ? msg.replace(/^Value error,\s*/i, "") : "Request failed");
    err.status = res.status;
    throw err;
  }
  return data;
}

export function getSummary() {
  return fetchJson("/api/stats/summary");
}

export function getAlerts() {
  return fetchJson("/api/alerts");
}

export function getChannels() {
  return fetchJson("/api/stats/channels");
}

export function getMedicines() {
  return fetchJson("/api/medicines");
}

export function getEffects(medicine = "") {
  const q = medicine ? `?medicine=${encodeURIComponent(medicine)}` : "";
  return fetchJson(`/api/effects${q}`);
}

export function getMonthlyStats(medicine = "") {
  const q = medicine ? `?medicine=${encodeURIComponent(medicine)}` : "";
  return fetchJson(`/api/stats/monthly${q}`);
}

export function getDailyStats({ month = "", medicine = "" } = {}) {
  const params = new URLSearchParams();
  if (month) params.set("month", month);
  if (medicine) params.set("medicine", medicine);
  const qs = params.toString();
  return fetchJson(`/api/stats/daily${qs ? `?${qs}` : ""}`);
}

export function getReports({ limit = 25, date = "", medicine = "", channel = "" } = {}) {
  const params = new URLSearchParams({ limit: String(limit), include_duplicates: "true" });
  if (date) params.set("date", date);
  if (medicine) params.set("medicine", medicine);
  if (channel) params.set("channel", channel);
  return fetchJson(`/api/reports?${params.toString()}`);
}

export function getDictionary() {
  return fetchJson("/api/dictionary");
}

export function submitReport({ consent, medicine, text, channel }) {
  const deviceId = getAnonDeviceId();
  const headers = { "Content-Type": "application/json" };
  if (deviceId) headers["X-Device-Id"] = deviceId;
  return fetchJson("/api/reports", {
    method: "POST",
    headers,
    body: JSON.stringify({ consent, medicine, text, channel }),
  });
}
