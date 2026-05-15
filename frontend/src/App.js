import { useState, useRef, useEffect } from "react";

const API = "http://127.0.0.1:8000";

const SUGGESTIONS = [
  { icon: "🏡", text: "Quelles sont les étapes pour acheter un bien immobilier ?" },
  { icon: "📋", text: "Quels diagnostics sont obligatoires avant une vente ?" },
  { icon: "🔑", text: "Quels sont les droits du locataire en cas de litige ?" },
  { icon: "💶", text: "Comment sont calculés les frais de notaire ?" },
  { icon: "🏦", text: "Comment fonctionne un crédit immobilier ?" },
  { icon: "📄", text: "Quelle est la durée légale d'un bail de location ?" },
];

export default function App() {
  const [messages,    setMessages]    = useState([]);
  const [question,    setQuestion]    = useState("");
  const [loading,     setLoading]     = useState(false);
  const [status,      setStatus]      = useState({ ready: false, loaded_files: [], total_chunks: 0, model: "" });
  const [uploading,   setUploading]   = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // ── Session ID — généré une seule fois au chargement de l'app ─────────────
  // Chaque utilisateur qui ouvre l'app a son propre ID unique
  const [sessionId, setSessionId] = useState(
    () => "session_" + Date.now() + "_" + Math.random().toString(36).slice(2)
    //     exemple : "session_1716825600000_k3f9x2"
  );

  const bottomRef = useRef(null);
  const inputRef  = useRef(null);

  // Vérifier l'état du backend au chargement
  useEffect(() => {
    fetch(`${API}/status`)
      .then(r => r.ok ? r.json() : null)
      .then(d => d && setStatus(d))
      .catch(() => {});
  }, []);

  // Auto-scroll vers le bas à chaque nouveau message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  // ── Upload PDFs ─────────────────────────────────────────────────────────────
  async function handleUpload(e) {
    const files = Array.from(e.target.files);
    if (!files.length) return;
    const form = new FormData();
    files.forEach(f => form.append("files", f));
    setUploading(true);
    addMessage("system", `⏳ Chargement de ${files.length} document(s)...`);
    try {
      const res  = await fetch(`${API}/upload`, { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);
      setStatus(s => ({ ...s, ready: true, loaded_files: data.files }));
      addMessage("system", `✅ ${data.message} (${data.chunks} segments créés)`);
    } catch (err) {
      addMessage("system", `❌ Erreur upload : ${err.message}`);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  // ── Envoyer une question ────────────────────────────────────────────────────
  async function handleSend(q) {
    const text = (q || question).trim();
    if (!text || loading) return;

    addMessage("user", text);
    setQuestion("");
    setLoading(true);

    try {
      const res = await fetch(`${API}/chat`, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify({
          question:   text,
          session_id: sessionId, // envoyer l'ID de session à chaque requête
        }),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);

      addMessage("assistant", data.answer, data.sources);

      // Si le backend a assigné un nouvel ID (première requête sans ID),
      // on le sauvegarde pour les prochaines requêtes
      if (data.session_id && data.session_id !== sessionId) {
        setSessionId(data.session_id);
      }

    } catch (err) {
      addMessage("assistant", `❌ Erreur : ${err.message}`);
    } finally {
      setLoading(false);
      setTimeout(() => inputRef.current?.focus(), 100);
    }
  }

  // ── Effacer la conversation ─────────────────────────────────────────────────
  function clearChat() {
    // 1. Dire au backend d'effacer l'historique de cette session
    fetch(`${API}/session/${sessionId}`, { method: "DELETE" })
      .catch(() => {}); // ignorer les erreurs réseau ici

    // 2. Vider les messages affichés
    setMessages([]);

    // 3. Générer un nouveau session_id → nouvelle conversation propre
    setSessionId(
      "session_" + Date.now() + "_" + Math.random().toString(36).slice(2)
    );
  }

  function addMessage(role, text, sources = []) {
    setMessages(prev => [...prev, { role, text, sources, id: Date.now() + Math.random() }]);
  }

  function handleKey(e) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); }
  }

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <div style={s.root}>

      {/* ══ SIDEBAR ══ */}
      <aside style={s.sidebar(sidebarOpen)}>
        <div style={s.sidebarHeader}>
          <span style={s.sidebarLogo}>🏠</span>
          <span style={s.sidebarTitle}>ImmoBot</span>
          <button style={s.closeBtn} onClick={() => setSidebarOpen(false)}>✕</button>
        </div>

        {/* Documents indexés */}
        <div style={s.sidebarSection}>
          <div style={s.sidebarLabel}>📂 Documents indexés</div>
          {status.loaded_files.length === 0
            ? <div style={s.noFiles}>Aucun document chargé</div>
            : status.loaded_files.map((f, i) => (
                <div key={i} style={s.fileItem}>
                  <span>📄</span>
                  <span style={s.fileName}>{f}</span>
                </div>
              ))
          }
          {status.total_chunks > 0 && (
            <div style={s.chunksBadge}>{status.total_chunks} segments indexés</div>
          )}
        </div>

        {/* Upload */}
        <div style={s.sidebarSection}>
          <div style={s.sidebarLabel}>📤 Ajouter des documents</div>
          <label style={s.uploadBtnSide}>
            {uploading ? "⏳ Indexation..." : "Charger des PDFs"}
            <input type="file" accept=".pdf" multiple hidden onChange={handleUpload} disabled={uploading} />
          </label>
        </div>

        {/* Infos système */}
        <div style={s.sidebarSection}>
          <div style={s.sidebarLabel}>⚙️ Système</div>
          <div style={s.infoRow}>
            <span>Modèle</span>
            <span style={s.infoVal}>{status.model || "llama3"}</span>
          </div>
          <div style={s.infoRow}>
            <span>Statut</span>
            <span style={{ color: status.ready ? "#34d399" : "#fbbf24", fontWeight: 600 }}>
              {status.ready ? "Prêt" : "En attente"}
            </span>
          </div>
          {/* Afficher le session ID (premiers 20 caractères) */}
          <div style={s.infoRow}>
            <span>Session</span>
            <span style={{ ...s.infoVal, fontSize: 10, color: "#6b7280" }}>
              {sessionId.slice(0, 20)}...
            </span>
          </div>
        </div>

        {/* Bouton effacer */}
        <button style={s.clearBtn} onClick={clearChat}>
          🗑 Effacer la conversation
        </button>
      </aside>

      {/* ══ PANEL PRINCIPAL ══ */}
      <div style={s.main}>

        {/* Header */}
        <header style={s.header}>
          <div style={s.headerLeft}>
            <button style={s.menuBtn} onClick={() => setSidebarOpen(o => !o)}>☰</button>
            <div style={s.headerLogo}>🏠</div>
            <div>
              <div style={s.headerTitle}>ImmoBot</div>
              <div style={s.headerSub}>Conseiller Immobilier & Juridique</div>
            </div>
          </div>
          <div style={s.statusDot(status.ready)} title={status.ready ? "Index prêt" : "Aucun document"} />
        </header>

        {/* Zone de chat */}
        <div style={s.chat}>

          {/* Écran de bienvenue */}
          {messages.length === 0 && (
            <div style={s.welcome}>
              <div style={s.welcomeEmoji}>🏠</div>
              <h1 style={s.welcomeTitle}>Bonjour, je suis ImmoBot</h1>
              <p style={s.welcomeSub}>
                Votre conseiller immobilier et juridique. Je vous accompagne dans vos
                démarches d'achat, de vente, de location et de financement immobilier en France.
              </p>
              {!status.ready && (
                <div style={s.warningBox}>
                  ⚠️ Aucun document chargé. Cliquez sur <strong>☰</strong> puis <strong>Charger des PDFs</strong> pour commencer.
                </div>
              )}
              {status.ready && (
                <>
                  <p style={s.suggestLabel}>Questions fréquentes :</p>
                  <div style={s.suggestGrid}>
                    {SUGGESTIONS.map((sg, i) => (
                      <button key={i} style={s.suggestCard} onClick={() => handleSend(sg.text)}>
                        <span style={s.suggestIcon}>{sg.icon}</span>
                        <span style={s.suggestText}>{sg.text}</span>
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}

          {/* Messages */}
          {messages.map(msg => (
            <div key={msg.id} style={s.msgRow(msg.role)}>

              {msg.role !== "user" && (
                <div style={s.avatar(msg.role)}>
                  {msg.role === "assistant" ? "🏠" : "⚙️"}
                </div>
              )}

              <div style={s.bubble(msg.role)}>
                {msg.role === "assistant" && (
                  <div style={s.bubbleLabel}>ImmoBot — Conseiller Immobilier</div>
                )}
                <div style={s.bubbleText}>{msg.text}</div>
                {msg.sources?.length > 0 && (
                  <div style={s.sourcesBox}>
                    <div style={s.sourcesTitle}>📄 Sources consultées :</div>
                    <div style={s.sourcesChips}>
                      {msg.sources.map((src, i) => (
                        <span key={i} style={s.chip}>{src}</span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {msg.role === "user" && (
                <div style={s.avatar("user")}>👤</div>
              )}
            </div>
          ))}

          {/* Indicateur de frappe */}
          {loading && (
            <div style={s.msgRow("assistant")}>
              <div style={s.avatar("assistant")}>🏠</div>
              <div style={{ ...s.bubble("assistant"), padding: "14px 18px" }}>
                <div style={s.bubbleLabel}>ImmoBot — Conseiller Immobilier</div>
                <div style={s.typingDots}>
                  {[0, 1, 2].map(i => <span key={i} style={s.dot(i)} />)}
                </div>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Barre de saisie */}
        <div style={s.inputBar}>
          <textarea
            ref={inputRef}
            style={s.textarea}
            rows={2}
            placeholder="Posez votre question immobilière ou juridique... (Entrée pour envoyer)"
            value={question}
            onChange={e => setQuestion(e.target.value)}
            onKeyDown={handleKey}
            disabled={loading}
          />
          <button
            style={s.sendBtn(loading || !question.trim())}
            onClick={() => handleSend()}
            disabled={loading || !question.trim()}
          >
            Envoyer
          </button>
        </div>
      </div>

      <style>{`
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { background: #0f1117; }
        @keyframes bounce {
          0%, 80%, 100% { transform: translateY(0); opacity: 0.3; }
          40% { transform: translateY(-6px); opacity: 1; }
        }
        textarea:focus { outline: 2px solid #1B6840; }
        ::-webkit-scrollbar { width: 5px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: #2d3748; border-radius: 3px; }
      `}</style>
    </div>
  );
}

// ── Design tokens ─────────────────────────────────────────────────────────────
const GREEN = "#1B6840";
const LIGHT = "#D1FAE5";
const GREEN2 = "#145232";
const WHITE = "#ffffff";
const BG = "#f4f6f8";

const s = {
  root: {
    display: "flex", height: "100vh", overflow: "hidden",
    fontFamily: "'Segoe UI', system-ui, sans-serif",
  },
  sidebar: (open) => ({
    width: open ? 280 : 0, minWidth: open ? 280 : 0,
    overflow: "hidden", background: "#111827",
    borderRight: "1px solid #1f2937",
    display: "flex", flexDirection: "column",
    transition: "all 0.25s ease", flexShrink: 0,
  }),
  sidebarHeader: {
    display: "flex", alignItems: "center", gap: 10,
    padding: "18px 16px", borderBottom: "1px solid #1f2937",
  },
  sidebarLogo: { fontSize: 22 },
  sidebarTitle: { color: "#f9fafb", fontWeight: 700, fontSize: 16, flex: 1 },
  closeBtn: {
    background: "none", border: "none", color: "#6b7280",
    cursor: "pointer", fontSize: 16, padding: 4,
  },
  sidebarSection: { padding: "16px", borderBottom: "1px solid #1f2937" },
  sidebarLabel: {
    color: "#6b7280", fontSize: 11, fontWeight: 700,
    textTransform: "uppercase", letterSpacing: "0.8px", marginBottom: 10,
  },
  noFiles: { color: "#4b5563", fontSize: 13, fontStyle: "italic" },
  fileItem: {
    display: "flex", gap: 8, alignItems: "center",
    padding: "5px 0", color: "#d1d5db", fontSize: 13,
  },
  fileName: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  chunksBadge: {
    marginTop: 10, background: "#1f2937", color: "#34d399",
    padding: "4px 10px", borderRadius: 20, fontSize: 11,
    display: "inline-block", fontWeight: 600,
  },
  uploadBtnSide: {
    display: "block", background: GREEN, color: WHITE,
    padding: "9px 0", borderRadius: 8, textAlign: "center",
    cursor: "pointer", fontSize: 13, fontWeight: 600, userSelect: "none",
  },
  infoRow: {
    display: "flex", justifyContent: "space-between",
    color: "#9ca3af", fontSize: 13, padding: "4px 0",
  },
  infoVal: { color: "#e5e7eb", fontWeight: 500 },
  clearBtn: {
    margin: "auto 16px 16px", background: "none",
    border: "1px solid #374151", color: "#6b7280",
    padding: "8px 0", borderRadius: 8, cursor: "pointer",
    fontSize: 13, transition: "all 0.2s",
  },
  main: {
    flex: 1, display: "flex", flexDirection: "column",
    background: BG, overflow: "hidden",
  },
  header: {
    background: WHITE, borderBottom: "1px solid #e5e7eb",
    padding: "12px 20px", display: "flex", alignItems: "center",
    justifyContent: "space-between", flexShrink: 0,
    boxShadow: "0 1px 3px rgba(0,0,0,0.06)",
  },
  headerLeft: { display: "flex", alignItems: "center", gap: 12 },
  menuBtn: {
    background: "none", border: "none",
    fontSize: 20, cursor: "pointer", color: "#374151", padding: "4px 6px",
  },
  headerLogo: {
    width: 38, height: 38, background: GREEN, borderRadius: 10,
    display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20,
  },
  headerTitle: { fontWeight: 700, fontSize: 16, color: "#111827" },
  headerSub:   { fontSize: 11, color: "#6b7280", marginTop: 1 },
  statusDot: (ready) => ({
    width: 10, height: 10, borderRadius: "50%",
    background: ready ? "#34d399" : "#fbbf24",
    boxShadow: ready ? "0 0 6px #34d39980" : "0 0 6px #fbbf2480",
  }),
  chat: {
    flex: 1, overflowY: "auto", padding: "28px 20px",
    display: "flex", flexDirection: "column", gap: 20,
  },
  welcome: {
    maxWidth: 640, margin: "20px auto 0", textAlign: "center", padding: "0 10px",
  },
  welcomeEmoji: { fontSize: 56, marginBottom: 14 },
  welcomeTitle: { fontSize: 26, fontWeight: 800, color: GREEN2, marginBottom: 10 },
  welcomeSub:   { fontSize: 14, color: "#6b7280", lineHeight: 1.7, marginBottom: 20 },
  warningBox: {
    background: "#fef3c7", border: "1px solid #fde68a",
    borderRadius: 10, padding: "12px 16px",
    fontSize: 13, color: "#92400e", marginBottom: 16,
  },
  suggestLabel: {
    fontSize: 12, color: "#9ca3af", fontWeight: 600,
    marginBottom: 12, textTransform: "uppercase", letterSpacing: "0.5px",
  },
  suggestGrid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, textAlign: "left" },
  suggestCard: {
    background: WHITE, border: "1px solid #e5e7eb", borderRadius: 10,
    padding: "12px 14px", cursor: "pointer", display: "flex", gap: 10,
    alignItems: "flex-start", transition: "all 0.15s",
    boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
  },
  suggestIcon: { fontSize: 18, flexShrink: 0 },
  suggestText: { fontSize: 12, color: "#374151", lineHeight: 1.4, textAlign: "left" },
  msgRow: (role) => ({
    display: "flex", gap: 12, maxWidth: 780, width: "100%",
    alignSelf: role === "user" ? "flex-end" : "flex-start",
    flexDirection: role === "user" ? "row-reverse" : "row",
    alignItems: "flex-start",
  }),
  avatar: (role) => ({
    width: 36, height: 36, borderRadius: "50%", flexShrink: 0,
    display: "flex", alignItems: "center", justifyContent: "center", fontSize: 17,
    background: role === "user" ? "#dbeafe" : role === "assistant" ? LIGHT : "#fef9c3",
    border: `2px solid ${role === "user" ? "#93c5fd" : role === "assistant" ? "#6ee7b7" : "#fde68a"}`,
  }),
  bubble: (role) => ({
    background: role === "user" ? GREEN : role === "system" ? "#fefce8" : WHITE,
    color: role === "user" ? WHITE : "#1f2937",
    padding: "14px 18px",
    borderRadius: role === "user" ? "18px 4px 18px 18px" : "4px 18px 18px 18px",
    boxShadow: "0 1px 4px rgba(0,0,0,0.08)",
    border: `1px solid ${role === "user" ? "transparent" : role === "system" ? "#fde68a" : "#e5e7eb"}`,
    maxWidth: "85%",
  }),
  bubbleLabel: {
    fontSize: 10, fontWeight: 700, color: GREEN,
    textTransform: "uppercase", letterSpacing: "0.8px", marginBottom: 6,
  },
  bubbleText: { fontSize: 14, lineHeight: 1.7, whiteSpace: "pre-wrap" },
  sourcesBox: { marginTop: 12, paddingTop: 10, borderTop: "1px solid #e5e7eb" },
  sourcesTitle: { fontSize: 11, fontWeight: 700, color: "#6b7280", marginBottom: 6 },
  sourcesChips: { display: "flex", flexWrap: "wrap", gap: 6 },
  chip: {
    background: LIGHT, color: GREEN2, fontSize: 11,
    padding: "3px 10px", borderRadius: 20, fontWeight: 600,
    border: "1px solid #a7f3d0",
  },
  typingDots: { display: "flex", gap: 5, alignItems: "center", height: 22 },
  dot: (i) => ({
    width: 8, height: 8, borderRadius: "50%", background: GREEN,
    display: "inline-block",
    animation: `bounce 1.2s ease-in-out ${i * 0.2}s infinite`,
  }),
  inputBar: {
    display: "flex", gap: 10, padding: "14px 20px",
    background: WHITE, borderTop: "1px solid #e5e7eb",
    flexShrink: 0, boxShadow: "0 -1px 4px rgba(0,0,0,0.04)",
  },
  textarea: {
    flex: 1, padding: "11px 15px", borderRadius: 10,
    border: "1px solid #d1d5db", fontSize: 14,
    resize: "none", fontFamily: "inherit", lineHeight: 1.5, background: "#f9fafb",
  },
  sendBtn: (disabled) => ({
    background: disabled ? "#e5e7eb" : GREEN,
    color: disabled ? "#9ca3af" : WHITE,
    border: "none", borderRadius: 10, padding: "0 24px",
    cursor: disabled ? "not-allowed" : "pointer",
    fontWeight: 700, fontSize: 14, transition: "all 0.2s", flexShrink: 0,
  }),
};