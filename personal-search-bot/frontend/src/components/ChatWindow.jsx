import { useState, useRef, useEffect } from "react";
import MessageBubble from "./MessageBubble";
import { sendChatStream } from "../api/client";

export default function ChatWindow({ sourceFilter }) {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: "안녕하세요! 개인 지식 검색 챗봇입니다. 문서에 대해 무엇이든 물어보세요.",
      sources: [],
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function buildApiHistory() {
    return messages
      .filter((m) => m.role !== "system")
      .slice(-20)
      .map((m) => ({ role: m.role, content: m.content }));
  }

  async function handleSend() {
    const query = input.trim();
    if (!query || loading) return;

    setInput("");
    setLoading(true);

    const userMsg = { role: "user", content: query, sources: [] };
    setMessages((prev) => [...prev, userMsg]);

    const botMsg = { role: "assistant", content: "", sources: [] };
    setMessages((prev) => [...prev, botMsg]);

    try {
      const history = buildApiHistory();
      const stream = sendChatStream({
        query,
        history,
        sourceFilter: sourceFilter.length > 0 ? sourceFilter : undefined,
      });

      for await (const event of stream) {
        if (event.type === "sources") {
          setMessages((prev) => {
            const updated = [...prev];
            updated[updated.length - 1] = {
              ...updated[updated.length - 1],
              sources: event.data,
            };
            return updated;
          });
        } else if (event.type === "token") {
          setMessages((prev) => {
            const updated = [...prev];
            const last = updated[updated.length - 1];
            updated[updated.length - 1] = {
              ...last,
              content: last.content + event.data,
            };
            return updated;
          });
        }
      }
    } catch (err) {
      setMessages((prev) => {
        const updated = [...prev];
        updated[updated.length - 1] = {
          ...updated[updated.length - 1],
          content: `오류가 발생했습니다: ${err.message}`,
        };
        return updated;
      });
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  }

  function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  return (
    <div style={styles.container}>
      <div style={styles.messages}>
        {messages.map((msg, i) => (
          <MessageBubble key={i} message={msg} />
        ))}
        {loading && (
          <div style={styles.typingIndicator}>
            <span />
            <span />
            <span />
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div style={styles.inputArea}>
        <textarea
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="문서에 대해 질문하세요... (Shift+Enter: 줄바꿈)"
          rows={2}
          style={styles.textarea}
          disabled={loading}
        />
        <button
          onClick={handleSend}
          disabled={loading || !input.trim()}
          style={{
            ...styles.sendBtn,
            opacity: loading || !input.trim() ? 0.5 : 1,
          }}
        >
          {loading ? "⏳" : "전송"}
        </button>
      </div>

      <style>{`
        @keyframes bounce {
          0%, 80%, 100% { transform: translateY(0); }
          40% { transform: translateY(-6px); }
        }
        .typing-dot {
          display: inline-block;
          width: 8px; height: 8px;
          background: var(--text-secondary);
          border-radius: 50%;
          animation: bounce 1.2s infinite ease-in-out;
        }
        .typing-dot:nth-child(2) { animation-delay: 0.2s; }
        .typing-dot:nth-child(3) { animation-delay: 0.4s; }
      `}</style>
    </div>
  );
}

const styles = {
  container: {
    flex: 1,
    display: "flex",
    flexDirection: "column",
    overflow: "hidden",
    background: "var(--bg)",
  },
  messages: {
    flex: 1,
    overflowY: "auto",
    padding: "20px 24px",
  },
  typingIndicator: {
    display: "flex",
    gap: 4,
    padding: "8px 14px",
    marginBottom: 16,
  },
  inputArea: {
    display: "flex",
    gap: 8,
    padding: "12px 16px",
    borderTop: "1px solid var(--border)",
    background: "var(--surface)",
    alignItems: "flex-end",
  },
  textarea: {
    flex: 1,
    resize: "none",
    border: "1.5px solid var(--border)",
    borderRadius: 10,
    padding: "10px 14px",
    fontSize: 14,
    fontFamily: "inherit",
    background: "var(--bg)",
    color: "var(--text)",
    outline: "none",
    lineHeight: 1.5,
  },
  sendBtn: {
    padding: "10px 20px",
    background: "var(--primary)",
    color: "#fff",
    border: "none",
    borderRadius: 10,
    cursor: "pointer",
    fontSize: 14,
    fontWeight: 600,
    whiteSpace: "nowrap",
  },
};
