const SOURCE_ICONS = {
  samsung: "📝",
  local: "💻",
  onedrive: "☁️",
};

const SOURCE_COLORS = {
  samsung: "var(--samsung-color)",
  local: "var(--local-color)",
  onedrive: "var(--onedrive-color)",
};

export default function SourceCard({ source }) {
  const icon = SOURCE_ICONS[source.source_type] ?? "📄";
  const color = SOURCE_COLORS[source.source_type] ?? "var(--primary)";
  const scoreColor = source.score >= 0.7 ? "var(--score-good)" : "var(--score-mid)";

  function handleClick() {
    if (source.source_type === "local" && source.source_path) {
      navigator.clipboard.writeText(source.source_path).catch(() => {});
    }
  }

  return (
    <div
      style={{ ...styles.card, borderLeftColor: color }}
      onClick={handleClick}
      title={source.source_path || source.file_name}
    >
      <span style={styles.icon}>{icon}</span>
      <div style={styles.info}>
        <span style={styles.fileName}>{source.file_name || "Unknown"}</span>
        <span style={{ ...styles.score, color: scoreColor }}>
          {(source.score * 100).toFixed(0)}% 관련
        </span>
      </div>
    </div>
  );
}

const styles = {
  card: {
    display: "flex",
    alignItems: "center",
    gap: 8,
    padding: "6px 10px",
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderLeft: "3px solid",
    borderRadius: 6,
    cursor: "pointer",
    transition: "opacity 0.15s",
    minWidth: 140,
    maxWidth: 220,
  },
  icon: { fontSize: 16, flexShrink: 0 },
  info: { display: "flex", flexDirection: "column", gap: 1, minWidth: 0 },
  fileName: {
    fontSize: 12,
    fontWeight: 500,
    color: "var(--text)",
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
    maxWidth: 140,
  },
  score: { fontSize: 11, fontWeight: 600 },
};
