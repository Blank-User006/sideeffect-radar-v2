import { useEffect, useState } from "react";
import { fetchPhotoObjectUrl, getReportPhotos } from "../api.js";
import { IconClose } from "../icons.jsx";

// Reviewer-only view of a report's photos. Images are fetched with the reviewer
// passcode and shown from memory, so there is never a public photo link.
export default function PhotoViewer({ report, onClose }) {
  const [items, setItems] = useState([]);
  const [urls, setUrls] = useState({});
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const made = [];
    (async () => {
      try {
        const res = await getReportPhotos(report.id);
        if (!alive) return;
        const list = res.items || [];
        setItems(list);
        for (const p of list) {
          const u = await fetchPhotoObjectUrl(p.id);
          made.push(u);
          if (!alive) return;
          setUrls((prev) => ({ ...prev, [p.id]: u }));
        }
      } catch (err) {
        if (alive) setError(err.message || "Photos could not be loaded.");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
      made.forEach((u) => URL.revokeObjectURL(u));
    };
  }, [report.id]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="photo-modal-backdrop" onClick={onClose}>
      <div
        className="photo-modal card"
        role="dialog"
        aria-modal="true"
        aria-label={`Photos for report ${report.id}`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="card-header">
          <div>
            <h2 className="card-title">Photos for report #{report.id}</h2>
            <p className="card-subtitle">
              {report.medicine_standard}: {report.text_raw}
            </p>
          </div>
          <button type="button" className="btn-secondary" onClick={onClose}>
            <IconClose size={14} />
            Close
          </button>
        </div>

        {loading && items.length === 0 && <p className="card-subtitle">Loading...</p>}
        {error && <div className="error-banner">{error}</div>}
        {!loading && !error && items.length === 0 && (
          <p className="card-subtitle">These photos have already been deleted.</p>
        )}

        <div className="photo-modal-grid">
          {items.map((p) => (
            <figure key={p.id} className="photo-figure">
              {urls[p.id] ? (
                <img src={urls[p.id]} alt="Photo of the reported side effect" />
              ) : (
                <div className="photo-placeholder">Loading...</div>
              )}
              <figcaption className="card-subtitle">
                Deleted automatically on {String(p.delete_after).slice(0, 10)}
              </figcaption>
            </figure>
          ))}
        </div>

        <p className="card-subtitle" style={{ marginTop: 12 }}>
          Private to reviewers. Do not download or share these photos outside the review team.
        </p>
      </div>
    </div>
  );
}
