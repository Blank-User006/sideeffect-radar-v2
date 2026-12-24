import { useEffect, useState } from "react";
import { getDictionary } from "../api.js";
import { IconShield } from "../icons.jsx";

export default function About() {
  const [dict, setDict] = useState(null);

  useEffect(() => {
    getDictionary()
      .then((res) => setDict(res))
      .catch(() => {});
  }, []);

  return (
    <div className="page-container">
      <div className="top-header" style={{ marginBottom: 18 }}>
        <div>
          <h1>About SideEffect Radar v2</h1>
          <p className="header-subtitle">
            Rule-based Hinglish side-effect intake and pattern dashboard for human review.
          </p>
        </div>
      </div>

      <div className="privacy-note">
        <IconShield size={16} />
        <span>
          Not medical advice. This tool flags patterns for human drug-safety reviewers and
          never declares a medicine unsafe.
        </span>
      </div>

      <div className="about-grid">
        <div className="card">
          <h2 className="card-title">How extraction works</h2>
          <ul className="about-list">
            <li>Normalizes Hinglish text and handles repeated-letter spelling variants.</li>
            <li>Maps common brand names and medicine classes to standard drug names.</li>
            <li>Falls back to scanning the text when the medicine field is &ldquo;Don&apos;t know&rdquo;.</li>
            <li>Uses clause-level negation so negated symptoms are excluded.</li>
            <li>Detects explicit &ldquo;no reaction&rdquo; descriptions separately from side effects.</li>
            <li>Removes known synthetic generator artifacts such as &ldquo;koi symptom tha hi nahi&rdquo;.</li>
          </ul>
        </div>

        <div className="card">
          <h2 className="card-title">Privacy &amp; data protection</h2>
          <ul className="about-list">
            <li>18+ consent checkbox required before saving any report.</li>
            <li>No names, emails, phone numbers, or locations are collected or stored.</li>
            <li>Duplicate reports (same text + medicine within 10 min) are saved but excluded from counts and alerts.</li>
            <li>Rate limiting uses salted HMAC hashes of client IP and device ID strictly in memory — never written to disk, database, or logs.</li>
            <li>All demo data from <code>synthetic_responses_raw.tsv</code> is strictly labelled synthetic.</li>
          </ul>
        </div>
      </div>

      {dict && (
        <div className="card">
          <h2 className="card-title" style={{ marginBottom: 6 }}>
            Recognised dictionary summary
          </h2>
          <p className="card-subtitle" style={{ marginBottom: 14 }}>
            {dict.side_effects.length} standard side-effect terms · {dict.medicines.length}{" "}
            medicine mappings (served live from <code>GET /api/dictionary</code>)
          </p>
          <div className="tag-row" style={{ marginBottom: 16 }}>
            {dict.side_effects.map((term) => (
              <span key={term} className="tag tag-effect">
                {term}
              </span>
            ))}
          </div>
          <p className="card-subtitle">
            See <code>README.md</code> for the complete brand-to-generic and Hinglish pattern
            dictionary listing.
          </p>
        </div>
      )}
    </div>
  );
}
