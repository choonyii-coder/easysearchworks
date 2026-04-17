import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import SourceCard from "./SourceCard";

export default function MessageBubble({ message }) {
  const isUser = message.role === "user";

  return (
    <div style={{ ...styles.wrapper, justifyContent: isUser ? "flex-end" : "flex-start" }}>
      {!isUser && <span style={styles.avatar}>🤖</span>}
      <div style={styles.column}>
        <div
          style={{
            ...styles.bubble,
            background: isUser ? "var(--user-bubble)" : "var(--bot-bubble)",
            color: isUser ? "var(--user-text)" : "var(--bot-text)",
            borderRadius: isUser ? "18px 18px 4px 18px" : "18px 18px 18px 4px",
          }}
        >
          {isUser ? (
            <span style={styles.userText}>{message.content}</span>
          ) : (
            <div style={styles.markdown}>
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content}
              </ReactMarkdown>
            </div>
          )}
        </div>

        {!isUser && message.sources && message.sources.length > 0 && (
          <div style={styles.sources}>
            <span style={styles.sourcesLabel}>참조 문서</span>
            <div style={styles.cardsRow}>
              {message.sources.map((src, i) => (
                <SourceCard key={i} source={src} />
              ))}
            </div>
          </div>
        )}
      </div>
      {isUser && <span style={styles.avatar}>👤</span>}
    </div>
  );
}

const styles = {
  wrapper: {
    display: "flex",
    alignItems: "flex-start",
    gap: 8,
    marginBottom: 16,
  },
  column: { display: "flex", flexDirection: "column", gap: 8, maxWidth: "75%" },
  avatar: { fontSize: 22, flexShrink: 0, marginTop: 4 },
  bubble: {
    padding: "10px 14px",
    fontSize: 14,
    lineHeight: 1.6,
    wordBreak: "break-word",
  },
  userText: { whiteSpace: "pre-wrap" },
  markdown: {
    "& p": { marginBottom: 8 },
    "& code": { background: "rgba(0,0,0,0.1)", padding: "1px 4px", borderRadius: 3, fontSize: 13 },
    "& pre": { overflowX: "auto", padding: 8 },
  },
  sources: { display: "flex", flexDirection: "column", gap: 6 },
  sourcesLabel: { fontSize: 11, color: "var(--text-secondary)", fontWeight: 600 },
  cardsRow: { display: "flex", flexWrap: "wrap", gap: 6 },
};
