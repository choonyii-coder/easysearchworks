import { useState } from "react";
import ChatWindow from "./components/ChatWindow";
import SourceFilter from "./components/SourceFilter";

export default function App() {
  const [darkMode, setDarkMode] = useState(false);
  const [sourceFilter, setSourceFilter] = useState([]);

  function toggleDarkMode() {
    const next = !darkMode;
    setDarkMode(next);
    document.documentElement.setAttribute("data-theme", next ? "dark" : "");
  }

  return (
    <div style={styles.app}>
      <header style={styles.header}>
        <div style={styles.headerLeft}>
          <span style={styles.logo}>🔍</span>
          <span style={styles.title}>Personal Knowledge Bot</span>
        </div>
        <button onClick={toggleDarkMode} style={styles.themeBtn} title="다크모드 토글">
          {darkMode ? "☀️" : "🌙"}
        </button>
      </header>

      <div style={styles.main}>
        <SourceFilter activeFilters={sourceFilter} onFilterChange={setSourceFilter} />
        <ChatWindow sourceFilter={sourceFilter} />
      </div>
    </div>
  );
}

const styles = {
  app: {
    height: "100vh",
    display: "flex",
    flexDirection: "column",
    overflow: "hidden",
  },
  header: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    padding: "10px 20px",
    background: "var(--surface)",
    borderBottom: "1px solid var(--border)",
    flexShrink: 0,
  },
  headerLeft: { display: "flex", alignItems: "center", gap: 10 },
  logo: { fontSize: 22 },
  title: { fontSize: 17, fontWeight: 700, color: "var(--text)" },
  themeBtn: {
    background: "none",
    border: "none",
    fontSize: 20,
    cursor: "pointer",
    padding: 4,
    borderRadius: 6,
  },
  main: {
    flex: 1,
    display: "flex",
    overflow: "hidden",
  },
};
