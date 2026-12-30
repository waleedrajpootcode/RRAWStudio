import { useState } from "react";

const API = "http://127.0.0.1:8001/api/m90";

export function RenderCenter() {
  const [shotId, setShotId] = useState("");
  const [readiness, setReadiness] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  async function checkReadiness() {
    if (!shotId.trim()) return;
    setLoading(true);
    try {
      const r = await fetch(`${API}/readiness/${encodeURIComponent(shotId)}`);
      setReadiness(await r.json());
    } catch (e) { setReadiness({ error: String(e) }); }
    setLoading(false);
  }

  async function renderShot() {
    if (!shotId.trim()) return;
    setLoading(true);
    try {
      const r = await fetch(`${API}/render/${encodeURIComponent(shotId)}`, { method: "POST" });
      setResult(await r.json());
    } catch (e) { setResult({ error: String(e) }); }
    setLoading(false);
  }

  return (
    <div style={{ padding: 24, color: "#d8d8e0", fontFamily: "Inter, system-ui, sans-serif" }}>
      <h1 style={{ fontSize: 22, letterSpacing: 0.5, marginBottom: 12 }}>Render Center</h1>
      <div style={{ display: "flex", gap: 12, marginBottom: 20 }}>
        <input
          value={shotId}
          onChange={(e) => setShotId(e.target.value)}
          placeholder="Shot ID"
          style={{ padding: "10px 14px", background: "#14141c", color: "#e6e6ec",
                   border: "1px solid #2a2a38", borderRadius: 8, width: 320 }}
        />
        <button onClick={checkReadiness} disabled={loading}
          style={{ padding: "10px 18px", background: "#26263a", color: "#e6e6ec",
                   border: "1px solid #3a3a52", borderRadius: 8, cursor: "pointer" }}>
          Check Readiness
        </button>
        <button onClick={renderShot} disabled={loading}
          style={{ padding: "10px 18px", background: "#4a3aff", color: "#fff",
                   border: "none", borderRadius: 8, cursor: "pointer" }}>
          Render Shot
        </button>
      </div>
      {readiness && (
        <section style={{ background: "#11111a", border: "1px solid #23233a",
                          borderRadius: 12, padding: 18, marginBottom: 16 }}>
          <h2 style={{ fontSize: 15, color: "#a0a0c0", marginBottom: 10 }}>Readiness</h2>
          <pre style={{ fontSize: 12, color: "#c8c8dc", overflowX: "auto" }}>
            {JSON.stringify(readiness, null, 2)}
          </pre>
        </section>
      )}
      {result && (
        <section style={{ background: "#11111a", border: "1px solid #23233a",
                          borderRadius: 12, padding: 18 }}>
          <h2 style={{ fontSize: 15, color: "#a0a0c0", marginBottom: 10 }}>Render Result</h2>
          <pre style={{ fontSize: 12, color: "#c8c8dc", overflowX: "auto" }}>
            {JSON.stringify(result, null, 2)}
          </pre>
        </section>
      )}
    </div>
  );
}

export default RenderCenter;