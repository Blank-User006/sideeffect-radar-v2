import { useEffect, useState } from "react";
import {
  clearReviewerKey,
  getHealth,
  getReviewerKey,
  getSummary,
  subscribeReviewer,
  subscribeSlowServer,
} from "./api.js";
import {
  IconAbout,
  IconAlert,
  IconBrand,
  IconDashboard,
  IconReport,
  IconShield,
} from "./icons.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Report from "./pages/Report.jsx";
import Alerts from "./pages/Alerts.jsx";
import About from "./pages/About.jsx";
import ReviewerLogin from "./pages/ReviewerLogin.jsx";

// Pages only reviewers may open; everyone else is sent to the Report page
const REVIEWER_ROUTES = new Set(["/", "/alerts"]);

function getRouteFromLocation() {
  const p = window.location.pathname.replace(/\/+$/, "") || "/";
  if (p === "/report" || p === "/alerts" || p === "/about" || p === "/reviewer") return p;
  return "/";
}

function getSourceParam() {
  try {
    const params = new URLSearchParams(window.location.search);
    const src = (params.get("source") || params.get("channel") || "").toLowerCase();
    if (src === "qr" || src === "google_form" || src === "web") return src;
    return "web";
  } catch {
    return "web";
  }
}

export default function App() {
  const [route, setRoute] = useState(() => getRouteFromLocation());
  const [sourceParam, setSourceParam] = useState(() => getSourceParam());
  const [alertCount, setAlertCount] = useState(0);
  const [serverWaking, setServerWaking] = useState(false);
  const [hasKey, setHasKey] = useState(() => Boolean(getReviewerKey()));
  const [lockOpen, setLockOpen] = useState(false); // laptop without REVIEWER_KEY

  useEffect(() => {
    return subscribeSlowServer(setServerWaking);
  }, []);

  useEffect(() => subscribeReviewer(setHasKey), []);

  useEffect(() => {
    getHealth()
      .then((h) => setLockOpen(h.reviewer_lock === "open"))
      .catch(() => {});
  }, []);

  const isReviewer = hasKey || lockOpen;
  const shownRoute = REVIEWER_ROUTES.has(route) && !isReviewer ? "/report" : route;

  useEffect(() => {
    const onPop = () => {
      setRoute(getRouteFromLocation());
      setSourceParam(getSourceParam());
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    if (!isReviewer) return undefined;
    let mounted = true;
    getSummary()
      .then((s) => {
        if (mounted) setAlertCount(s.alert_count || 0);
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, [route, isReviewer]);

  const logOut = () => {
    clearReviewerKey();
    setLockOpen(false);
    navigate("/report");
  };

  const navigate = (path) => {
    if (window.location.pathname !== path || window.location.search) {
      window.history.pushState({}, "", path);
    }
    setRoute(path);
    setSourceParam(getSourceParam());
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <button
          type="button"
          className="sidebar-brand"
          onClick={() => navigate("/")}
          title="SideEffect Radar v2"
        >
          <IconBrand size={26} />
        </button>

        <nav className="sidebar-nav">
          {isReviewer && (
            <button
              type="button"
              className={`sidebar-btn ${shownRoute === "/" ? "active" : ""}`}
              onClick={() => navigate("/")}
            >
              <IconDashboard size={20} />
              <span>Dashboard</span>
            </button>
          )}

          <button
            type="button"
            className={`sidebar-btn ${shownRoute === "/report" ? "active" : ""}`}
            onClick={() => navigate("/report")}
          >
            <IconReport size={20} />
            <span>Report</span>
          </button>

          {isReviewer && (
            <button
              type="button"
              className={`sidebar-btn ${shownRoute === "/alerts" ? "active" : ""}`}
              onClick={() => navigate("/alerts")}
            >
              <IconAlert size={20} />
              <span>Alerts</span>
              {alertCount > 0 && <span className="sidebar-dot">{alertCount}</span>}
            </button>
          )}

          <button
            type="button"
            className={`sidebar-btn ${route === "/about" ? "active" : ""}`}
            onClick={() => navigate("/about")}
          >
            <IconAbout size={20} />
            <span>About</span>
          </button>
        </nav>

        <div className="sidebar-footer">
          {isReviewer ? (
            hasKey && (
              <button type="button" className="sidebar-btn" onClick={logOut} title="Log out of the reviewer view">
                <IconShield size={18} />
                <span>Log out</span>
              </button>
            )
          ) : (
            <button
              type="button"
              className={`sidebar-btn ${shownRoute === "/reviewer" ? "active" : ""}`}
              onClick={() => navigate("/reviewer")}
              title="Reviewer login"
            >
              <IconShield size={18} />
              <span>Reviewer</span>
            </button>
          )}
        </div>
      </aside>

      <main className="main-area">
        {serverWaking && (
          <p className="header-subtitle" role="status" style={{ padding: "10px 20px 0" }}>
            Starting the server, this can take up to a minute.
          </p>
        )}
        {shownRoute === "/" && <Dashboard navigate={navigate} onSummary={setAlertCount} />}
        {shownRoute === "/report" && (
          <Report sourceChannel={sourceParam} navigate={navigate} isReviewer={isReviewer} />
        )}
        {shownRoute === "/alerts" && <Alerts navigate={navigate} />}
        {shownRoute === "/about" && <About />}
        {shownRoute === "/reviewer" && <ReviewerLogin navigate={navigate} />}
      </main>
    </div>
  );
}
