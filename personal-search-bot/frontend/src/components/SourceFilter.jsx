import { useState, useEffect } from "react";
import { getStatus, triggerIndex } from "../api/client";

const SOURCE_LABELS = {
  samsung: { label: "삼성노트", icon: "📝", color: "var(--samsung-color)" },
  local: { label: "로컬파일", icon: "💻", color: "var(--local-color)" },
  onedrive: { label: "OneDrive", icon: "☁️", color: "var(--onedrive-color)" },
};

export default function SourceFilter({ activeFilters, onFilterChange }) {
  const [status, setStatus] = useState(null);
  const [indexing, setIndexing] = useState(false);
  const [lastSync, setLastSync] = useState(null);

  useEffect(() => {
    loadStatus();
    const interval = setInterval(loadStatus, 30000);
    return () => clearInterval(interval);
  }, []);

  async function loadStatus() {
    try {
      const s = await getStatus();
      setStatus(s);
    } catch {
      // silently ignore if backend isn't up yet
    }
  }

  function toggleFilter(source) {
    const next = activeFilters.includes(source)
      ? activeFilters.filter((s) => s !== source)
      : [...activeFilters, source];
    onFilterChange(next.length === 3 ? [] : next);
  }

  async function handleReindex(source) {
    setIndexing(true);
    try {
      await triggerIndex(source);
      setLastSync(new Date().toLocaleTimeString());
      setTimeout(loadStatus, 3000);
    } finally {
      setIndexing(false);
    }
  }

  const isActive = (src) =>
    activeFilters.length === 0 || activeFilters.includes(src);

  return (
    <aside style={styles.aside}>
      <div style={styles.header}>
        <span style={styles.title}>소스 필터</span>
      </div>

      <div style={styles.filters}>
        {Object.entries(SOURCE_LABELS).map(([key, { label, icon, color }]) => (
          <button
            key={key}
            onClick={() => toggleFilter(key)}
            style={{
              ...styles.filterBtn,
              borderColor: isActive(key) ? color : "var(--border)",
              background: isActive(key) ? `${color}22` : "transparent",
            }}
          >
            <span>{icon}</span>
            <span style={{ color: isActive(key) ? color : "var(--text-secondary)" }}>
              {label}
            </span>
            {status && (
              <span style={styles.count}>
                {status[key.replace("samsung", "samsung_notes").replace("local", "local_files").replace("onedrive", "onedrive_files")] ?? 0}
              </span>
            )}
          </button>
        ))}
      </div>

      <div style={styles.divider} />

      <div style={styles.indexSection}>
        <p style={styles.sectionTitle}>인덱싱</p>
        {["all", "local", "samsung", "onedrive"].map((src) => (
          <button
            key={src}
            onClick={() => handleReindex(src)}
            disabled={indexing}
            style={styles.indexBtn}
          >
            {indexing ? "⏳" : "🔄"} {src === "all" ? "전체 재인덱싱" : src}
          </button>
        ))}
        {lastSync && (
          <p style={styles.syncTime}>마지막 동기화: {lastSync}</p>
        )}
      </div>
    </aside>
  );
}

const styles = {
  aside: {
    width: 220,
    minWidth: 220,
    background: "var(--surface)",
    borderRight: "1px solid var(--border)",
    display: "flex",
    flexDirection: "column",
    padding: "16px 12px",
    gap: 8,
    overflowY: "auto",
  },
  header: { marginBottom: 8 },
  title: { fontWeight: 700, fontSize: 15, color: "var(--text)" },
  filters: { display: "flex", flexDirection: "column", gap: 6 },
  filterBtn: {
    display: "flex",
    alignItems: "center",
    gap: 8,
    padding: "8px 12px",
    border: "1.5px solid",
    borderRadius: 8,
    cursor: "pointer",
    background: "transparent",
    fontSize: 13,
    fontWeight: 500,
    transition: "all 0.15s",
    textAlign: "left",
  },
  count: {
    marginLeft: "auto",
    fontSize: 11,
    color: "var(--text-secondary)",
    background: "var(--bg)",
    borderRadius: 10,
    padding: "1px 6px",
  },
  divider: { height: 1, background: "var(--border)", margin: "8px 0" },
  indexSection: { display: "flex", flexDirection: "column", gap: 4 },
  sectionTitle: { fontSize: 12, color: "var(--text-secondary)", marginBottom: 4, fontWeight: 600 },
  indexBtn: {
    padding: "6px 10px",
    border: "1px solid var(--border)",
    borderRadius: 6,
    background: "var(--bg)",
    color: "var(--text)",
    cursor: "pointer",
    fontSize: 12,
    textAlign: "left",
  },
  syncTime: { fontSize: 11, color: "var(--text-secondary)", marginTop: 4 },
};
