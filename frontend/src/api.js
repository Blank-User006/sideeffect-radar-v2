const DEVICE_KEY = "sideeffect_radar_anon_device_id";
const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
const SLOW_REQUEST_MS = 5000;
const REVIEWER_KEY_STORE = "sideeffect_radar_reviewer_key";

// ---- Reviewer passcode (kept only for this browser tab session) ----
const reviewerListeners = new Set();

export function getReviewerKey() {
  try {
    return window.sessionStorage.getItem(REVIEWER_KEY_STORE) || "";
  } catch {
    return "";
  }
}

function notifyReviewer() {
  const has = Boolean(getReviewerKey());
  reviewerListeners.forEach((fn) => fn(has));
}

export function setReviewerKey(key) {
  try {
    window.sessionStorage.setItem(REVIEWER_KEY_STORE, key);
  } catch {
    // storage blocked: the key then only lasts until reload
  }
  notifyReviewer();
}

export function clearReviewerKey() {
  try {
    window.sessionStorage.removeItem(REVIEWER_KEY_STORE);
  } catch {
    // ignore
  }
  notifyReviewer();
}

export function subscribeReviewer(listener) {
  reviewerListeners.add(listener);
  return () => reviewerListeners.delete(listener);
}

let activeSlowCount = 0;
const slowListeners = new Set();

function notifySlowListeners() {
  const isSlow = activeSlowCount > 0;
  slowListeners.forEach((fn) => fn(isSlow));
}

export function subscribeSlowServer(listener) {
  slowListeners.add(listener);
  listener(activeSlowCount > 0);
  return () => slowListeners.delete(listener);
}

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

async function fetchJson(path, options = {}) {
  const url = `${API_BASE}${path}`;
  let markedSlow = false;
  const timer = window.setTimeout(() => {
    markedSlow = true;
    activeSlowCount += 1;
    notifySlowListeners();
  }, SLOW_REQUEST_MS);

  const reviewerKey = getReviewerKey();
  const finalOptions = { ...options, headers: { ...(options.headers || {}) } };
  if (reviewerKey) finalOptions.headers["X-Reviewer-Key"] = reviewerKey;

  let res;
  try {
    res = await fetch(url, finalOptions);
  } finally {
    window.clearTimeout(timer);
    if (markedSlow) {
      activeSlowCount = Math.max(0, activeSlowCount - 1);
      notifySlowListeners();
    }
  }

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
    // A wrong or expired passcode logs the reviewer out
    if (res.status === 401 && reviewerKey) clearReviewerKey();
    throw err;
  }
  return data;
}

export function getHealth() {
  return fetchJson("/api/health");
}

// Checks a passcode without saving it; resolves true or false
export async function checkReviewerKey(key) {
  const url = `${API_BASE}/api/reviewer/check`;
  const res = await fetch(url, { method: "POST", headers: { "X-Reviewer-Key": key } });
  if (res.status === 429) throw new Error("Too many wrong passcodes. Please wait a minute.");
  if (res.status === 503) throw new Error("Reviewer access is not set up on the server yet.");
  return res.ok;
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

export function getReviewQueue(kind = "effect", limit = 20) {
  return fetchJson(`/api/review-queue?kind=${encodeURIComponent(kind)}&limit=${limit}`);
}

export function getDictionary() {
  return fetchJson("/api/dictionary");
}

export function submitReport({ consent, medicine, text, channel, photos = [], photoConsent = false }) {
  const deviceId = getAnonDeviceId();
  const headers = { "Content-Type": "application/json" };
  if (deviceId) headers["X-Device-Id"] = deviceId;
  return fetchJson("/api/reports", {
    method: "POST",
    headers,
    body: JSON.stringify({ consent, medicine, text, channel, photos, photo_consent: photoConsent }),
  });
}

// ---- Report photos (reviewers only) ----
export function getReportPhotos(reportId) {
  return fetchJson(`/api/reports/${encodeURIComponent(reportId)}/photos`);
}

// Fetches one photo with the reviewer passcode and returns a temporary in-memory URL
export async function fetchPhotoObjectUrl(photoId) {
  const key = getReviewerKey();
  const res = await fetch(`${API_BASE}/api/photos/${encodeURIComponent(photoId)}`, {
    headers: key ? { "X-Reviewer-Key": key } : {},
  });
  if (res.status === 401) {
    if (key) clearReviewerKey();
    throw new Error("Please log in again as a reviewer.");
  }
  if (!res.ok) throw new Error("Photo could not be loaded.");
  return URL.createObjectURL(await res.blob());
}
