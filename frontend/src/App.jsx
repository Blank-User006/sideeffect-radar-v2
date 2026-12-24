import { useEffect, useState } from "react";
import { getSummary, subscribeSlowServer } from "./api.js";
import {
  IconAbout,
  IconAlert,
  IconBrand,
  IconDashboard,
  IconReport,
} from "./icons.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Report from "./pages/Report.jsx";
import Alerts from "./pages/Alerts.jsx";
import About from "./pages/About.jsx";

function getRouteFromLocation() {
  const p = window.location.pathname.replace(/\/+$/, "") || "/";
  if (p === "/report" || p === "/alerts" || p === "/about") return p;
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

  useEffect(() => {
    return subscribeSlowServer(setServerWaking);
  }, []);

  useEffect(() => {
    const onPop = () => {
      setRoute(getRouteFromLocation());
      setSourceParam(getSourceParam());
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    let mounted = true;
    getSummary()
      .then((s) => {
        if (mounted) setAlertCount(s.alert_count || 0);
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, [route]);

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
          <button
            type="button"
            className={`sidebar-btn ${route === "/" ? "active" : ""}`}
            onClick={() => navigate("/")}
          >
            <IconDashboard size={20} />
            <span>Dashboard</span>
          </button>

          <button
            type="button"
            className={`sidebar-btn ${route === "/report" ? "active" : ""}`}
            onClick={() => navigate("/report")}
          >
            <IconReport size={20} />
            <span>Report</span>
          </button>

          <button
            type="button"
            className={`sidebar-btn ${route === "/alerts" ? "active" : ""}`}
            onClick={() => navigate("/alerts")}
          >
            <IconAlert size={20} />
            <span>Alerts</span>
            {alertCount > 0 && <span className="sidebar-dot">{alertCount}</span>}
          </button>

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
          <button
            type="button"
            className={`sidebar-btn ${route === "/about" ? "active" : ""}`}
            onClick={() => navigate("/about")}
            title="Privacy & disclaimers"
          >
            <IconAbout size={18} />
            <span>Info</span>
          </button>
        </div>
      </aside>

      <main className="main-area">
        {serverWaking && (
          <p className="header-subtitle" role="status" style={{ padding: "10px 20px 0" }}>
            Starting the server, this can take up to a minute.
          </p>
        )}
        {route === "/" && <Dashboard navigate={navigate} onSummary={setAlertCount} />}
        {route === "/report" && <Report sourceChannel={sourceParam} navigate={navigate} />}
        {route === "/alerts" && <Alerts navigate={navigate} />}
        {route === "/about" && <About />}
      </main>
    </div>
  );
}
