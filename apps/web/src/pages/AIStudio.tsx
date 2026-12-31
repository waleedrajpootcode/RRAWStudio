import { useEffect, useState } from 'react';

const API = 'http://127.0.0.1:8001';

type ProviderStatus = {
  mode: string;
  configured: boolean;
  manual_mode_available: boolean;
  env: Record<string, unknown>;
  provider_is_replaceable: boolean;
  user_is_final_authority: boolean;
};

type Role = {
  id: string;
  name: string;
  scope: string;
  description: string;
};

type Conversation = {
  id: string;
  role_id?: string;
  title?: string;
  created_at?: string;
};

type ChatMessage = {
  id?: string;
  role: 'user' | 'assistant';
  content: string;
  provider?: string;
  status?: string;
};


const styles = {
  page: {
    minHeight: '100vh', background: '#0a0a0f', color: '#e5e7eb',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
    padding: '32px 48px', maxWidth: '1280px', margin: '0 auto',
  } as React.CSSProperties,
  header: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    marginBottom: '32px', paddingBottom: '24px',
    borderBottom: '1px solid rgba(139, 92, 246, 0.2)',
  } as React.CSSProperties,
  title: {
    fontSize: '32px', fontWeight: 700, letterSpacing: '-0.02em',
    background: 'linear-gradient(135deg, #a78bfa 0%, #60a5fa 100%)',
    WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent',
    margin: 0,
  } as React.CSSProperties,
  subtitle: {
    fontSize: '13px', color: '#9ca3af', marginTop: '4px',
  } as React.CSSProperties,
  tabs: {
    display: 'flex', gap: '4px', marginBottom: '24px',
    borderBottom: '1px solid rgba(255,255,255,0.05)',
  } as React.CSSProperties,
  tab: (active: boolean) => ({
    padding: '12px 20px', background: 'transparent',
    border: 'none', borderBottom: active ? '2px solid #8b5cf6' : '2px solid transparent',
    color: active ? '#e5e7eb' : '#6b7280', fontSize: '14px', fontWeight: 500,
    cursor: 'pointer',
  } as React.CSSProperties),
  panel: {
    background: 'rgba(24, 24, 32, 0.6)', borderRadius: '12px',
    padding: '24px', border: '1px solid rgba(139, 92, 246, 0.1)',
  } as React.CSSProperties,
  sectionTitle: {
    fontSize: '18px', fontWeight: 600, marginBottom: '16px', color: '#e5e7eb',
  } as React.CSSProperties,
  card: {
    background: 'rgba(15, 15, 20, 0.6)', borderRadius: '8px',
    padding: '16px', marginBottom: '12px',
    border: '1px solid rgba(255,255,255,0.05)',
  } as React.CSSProperties,
  badge: (variant: 'ok' | 'warn') => ({
    display: 'inline-block', padding: '2px 8px', borderRadius: '4px',
    fontSize: '11px', fontWeight: 600,
    background: variant === 'ok' ? 'rgba(34, 197, 94, 0.15)' : 'rgba(234, 179, 8, 0.15)',
    color: variant === 'ok' ? '#22c55e' : '#eab308',
  } as React.CSSProperties),
  roleCard: {
    background: 'rgba(15, 15, 20, 0.8)', borderRadius: '8px',
    padding: '16px', marginBottom: '10px',
    border: '1px solid rgba(139, 92, 246, 0.15)',
    cursor: 'pointer', transition: 'all 0.15s ease',
  } as React.CSSProperties,
  btn: {
    padding: '8px 16px', borderRadius: '6px',
    background: 'linear-gradient(135deg, #7c3aed 0%, #6366f1 100%)',
    color: '#fff', border: 'none', fontSize: '13px', fontWeight: 500,
    cursor: 'pointer',
  } as React.CSSProperties,
  pre: {
    background: 'rgba(0,0,0,0.4)', padding: '12px', borderRadius: '6px',
    fontSize: '12px', fontFamily: 'monospace', color: '#a5b4fc',
    overflowX: 'auto', margin: 0,
  } as React.CSSProperties,
};

type AIStudioProps = {
  activeProjectId?: string | null;
};

export default function AIStudio({ activeProjectId = null }: AIStudioProps) {
  const [provider, setProvider] = useState<ProviderStatus | null>(null);
  const [roles, setRoles] = useState<Role[]>([]);
  const [tab, setTab] = useState<'provider' | 'roles' | 'partner' | 'characters' | 'subtitles' | 'length'>('provider');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRole, setSelectedRole] = useState<Role | null>(null);
  const [preparedPrompt, setPreparedPrompt] = useState<string>('');
  const [partnerMessages, setPartnerMessages] = useState<ChatMessage[]>([]);
  const [characters, setCharacters] = useState<any[]>([]);
  const [selectedCharacter, setSelectedCharacter] = useState<any>(null);
  const [characterImpact, setCharacterImpact] = useState<any>(null);
  const [subtitleShotId, setSubtitleShotId] = useState('');
  const [subtitles, setSubtitles] = useState<any>(null);
  const [subtitleLoading, setSubtitleLoading] = useState(false);
  const analyzeLength = async () => {
    setLengthLoading(true);
    setLengthError(null);
    setLengthResult(null);
    try {
      const body: Record<string, unknown> = {
        project_id: projectId || null,
        target_duration_minutes: Number(lengthTargetDuration),
        idea: lengthIdea,
        use_ai: true,
      };
      if (lengthEstimatedScenes.trim()) {
        body.estimated_scene_count = Number(lengthEstimatedScenes);
      }

      const res = await fetch(`${API}/api/ai/length/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.detail || `HTTP ${res.status}`);
      }
      setLengthResult(data);
    } catch (e) {
      setLengthError(String(e));
    } finally {
      setLengthLoading(false);
    }
  };

  const [partnerInput, setPartnerInput] = useState('');
  const [partnerLoading, setPartnerLoading] = useState(false);
  const [lengthTargetDuration, setLengthTargetDuration] = useState(5);
  const [lengthEstimatedScenes, setLengthEstimatedScenes] = useState('');
  const [lengthIdea, setLengthIdea] = useState('');
  const [lengthLoading, setLengthLoading] = useState(false);
  const [lengthResult, setLengthResult] = useState<any>(null);
  const [lengthError, setLengthError] = useState<string | null>(null);
  const [projectId, setProjectId] = useState<string>(activeProjectId ?? '');

  const refresh = () => {
    setLoading(true);
    setError(null);
    Promise.all([
      fetch(`${API}/api/ai/provider/status`).then(r => r.json()),
      fetch(`${API}/api/ai/roles`).then(r => r.json()),
    ])
      .then(([p, r]) => {
        setProvider(p);
        setRoles(r.roles || []);
        setLoading(false);
      })
      .catch(e => {
        setError(String(e));
        setLoading(false);
      });
  };

  useEffect(() => { refresh(); }, []);

  useEffect(() => {
    setProjectId(activeProjectId ?? '');
    setCharacters([]);
    setSelectedCharacter(null);
    setCharacterImpact(null);
  }, [activeProjectId]);

  const sendPartnerMessage = async () => {
    if (!partnerInput.trim()) return;
    const userMsg: ChatMessage = { role: 'user', content: partnerInput };
    setPartnerMessages(prev => [...prev, userMsg]);
    setPartnerInput('');
    setPartnerLoading(true);
    try {
      const res = await fetch(`${API}/api/ai/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project_id: projectId.trim() || null,
          message: userMsg.content,
          provider: null,
        }),
      });
      const j = await res.json();
      const content = j.content || j.prompt || j.message || '(no content)';
      const assistantMsg: ChatMessage = {
        role: 'assistant',
        content,
        provider: j.provider,
        status: j.status,
      };
      setPartnerMessages(prev => [...prev, assistantMsg]);
    } catch (e) {
      setPartnerMessages(prev => [...prev, { role: 'assistant', content: 'Error: ' + String(e) }]);
    } finally {
      setPartnerLoading(false);
    }
  };

  const loadCharacters = async () => {
    if (!projectId.trim()) {
      setCharacters([]);
      return;
    }
    try {
      const res = await fetch(`${API}/api/projects/${encodeURIComponent(projectId.trim())}/characters`);
      const j = await res.json();
      setCharacters(Array.isArray(j) ? j : (j.characters || j.items || j.data || []));
    } catch (e) {
      setCharacters([]);
    }
  };

  const loadCharacterDetail = async (cid: string) => {
    if (!projectId.trim() || !cid) return;
    try {
      const res = await fetch(`${API}/api/projects/${encodeURIComponent(projectId.trim())}/characters/${encodeURIComponent(cid)}`);
      const j = await res.json();
      setSelectedCharacter(j);
      setCharacterImpact(null);
    } catch (e) {
      setSelectedCharacter(null);
    }
  };

  const loadCharacterImpact = async (cid: string) => {
    if (!projectId.trim() || !cid) return;
    try {
      const res = await fetch(`${API}/api/projects/${encodeURIComponent(projectId.trim())}/characters/${encodeURIComponent(cid)}/change-impact`);
      const j = await res.json();
      setCharacterImpact(j);
    } catch (e) {
      setCharacterImpact({ error: String(e) });
    }
  };

  const loadSubtitles = async () => {
    if (!subtitleShotId.trim()) return;
    setSubtitleLoading(true);
    try {
      const res = await fetch(`${API}/api/shots/${subtitleShotId.trim()}/subtitles`);
      const j = await res.json();
      setSubtitles(j);
    } catch (e) {
      setSubtitles({ error: String(e) });
    } finally {
      setSubtitleLoading(false);
    }
  };

  const generateSubtitles = async () => {
    if (!subtitleShotId.trim()) return;
    setSubtitleLoading(true);
    try {
      const res = await fetch(`${API}/api/shots/${subtitleShotId.trim()}/subtitles/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });
      const j = await res.json();
      setSubtitles(j);
    } catch (e) {
      setSubtitles({ error: String(e) });
    } finally {
      setSubtitleLoading(false);
    }
  };

  const prepareRole = async (roleId: string) => {
    try {
      const res = await fetch(`${API}/api/ai/roles/${roleId}/prepare`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ context: '', question: '' }),
      });
      const j = await res.json();
      setPreparedPrompt(j.prompt || '(no prompt)');
    } catch (e) {
      setPreparedPrompt('Error: ' + String(e));
    }
  };

  if (loading) {
    return <div style={styles.page}><div style={{ padding: 24 }}>Loading AI Studio...</div></div>;
  }

  return (
    <div style={styles.page}>
      <div style={styles.header}>
        <div>
          <h1 style={styles.title}>AI Studio</h1>
          <div style={styles.subtitle}>RRAW Studio — Creative Partner · Not autonomous · You are final authority</div>
        </div>
        <button style={styles.btn} onClick={refresh}>Refresh</button>
      </div>

      {error && (
        <div style={{ ...styles.card, borderColor: 'rgba(239, 68, 68, 0.3)' }}>
          <span style={{ color: '#ef4444' }}>Error: {error}</span>
        </div>
      )}

      <div style={styles.tabs}>
        <button style={styles.tab(tab === 'provider')} onClick={() => setTab('provider')}>
          Provider
        </button>
        <button style={styles.tab(tab === 'roles')} onClick={() => setTab('roles')}>
          AI Roles ({roles.length})
        </button>
        <button style={styles.tab(tab === 'partner')} onClick={() => setTab('partner')}>
          AI Partner
        </button>
        <button style={styles.tab(tab === 'characters')} onClick={() => setTab('characters')}>
          Characters
        </button>
        <button style={styles.tab(tab === 'subtitles')} onClick={() => setTab('subtitles')}>
          Subtitles
        </button>
        <button style={styles.tab(tab === 'length')} onClick={() => setTab('length')}>
          Length
        </button>
      </div>

      {tab === 'provider' && provider && (
        <div style={styles.panel}>
          <div style={styles.sectionTitle}>Provider Configuration</div>
          <div style={styles.card}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '12px' }}>
              <span style={{ fontSize: '14px' }}>Current mode:</span>
              <span style={styles.badge(provider.configured ? 'ok' : 'warn')}>
                {provider.mode.toUpperCase()}
              </span>
              {provider.configured && <span style={styles.badge('ok')}>CONFIGURED</span>}
            </div>
            <div style={{ fontSize: '13px', color: '#9ca3af', lineHeight: 1.6 }}>
              <div>Manual mode available: <strong>{String(provider.manual_mode_available)}</strong></div>
              <div>Provider replaceable: <strong>{String(provider.provider_is_replaceable)}</strong></div>
              <div>User is final authority: <strong>{String(provider.user_is_final_authority)}</strong></div>
            </div>
          </div>

          <div style={styles.sectionTitle}>Environment Variables</div>
          <pre style={styles.pre}>{JSON.stringify(provider.env, null, 2)}</pre>

          <div style={styles.sectionTitle} >Quick Start</div>
          <div style={{ fontSize: '13px', color: '#9ca3af', lineHeight: 1.7 }}>
            <p>
              <strong style={{ color: '#e5e7eb' }}>Default mode is MANUAL (zero cost, no API key).</strong><br/>
              Pick a role → prepare prompt → paste into DeepSeek Web / Gemini Web / Google AI Studio → paste response back.
            </p>
            <p>
              To use a provider: set the 4 environment variables and restart the backend.
              Manual mode stays available as fallback.
            </p>
          </div>
        </div>
      )}

      {tab === 'roles' && (
        <div style={styles.panel}>
          <div style={styles.sectionTitle}>AI Role Templates ({roles.length})</div>
          <div style={{ fontSize: '12px', color: '#6b7280', marginBottom: '16px' }}>
            Role templates are system prompts. Not autonomous agents. Every response requires your approval.
          </div>

          {roles.map(role => (
            <div key={role.id} style={styles.roleCard}
              onClick={() => { setSelectedRole(role); setPreparedPrompt(''); prepareRole(role.id); }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                <div style={{ fontSize: '14px', fontWeight: 600, color: '#e5e7eb' }}>{role.name}</div>
                <span style={{ fontSize: '11px', color: '#8b5cf6', textTransform: 'uppercase' }}>
                  {role.scope}
                </span>
              </div>
              <div style={{ fontSize: '12px', color: '#9ca3af' }}>{role.description}</div>
            </div>
          ))}

          {selectedRole && (
            <div style={{ ...styles.card, marginTop: '24px', borderColor: 'rgba(139, 92, 246, 0.3)' }}>
              <div style={{ fontSize: '15px', fontWeight: 600, marginBottom: '8px' }}>
                {selectedRole.name} — Prepared Prompt
              </div>
              <div style={{ fontSize: '12px', color: '#9ca3af', marginBottom: '12px' }}>
                Copy this prompt into your web AI tool (DeepSeek Web / Gemini Web / Google AI Studio).
                Then paste the AI reply back into RRAW for approval.
              </div>
              <pre style={{ ...styles.pre, whiteSpace: 'pre-wrap', maxHeight: '300px', overflow: 'auto' }}>
                {preparedPrompt || '(loading prompt...)'}
              </pre>
            </div>
          )}
        </div>
      )}

      {tab === 'partner' && (
        <div style={styles.panel}>
          <div style={styles.sectionTitle}>AI Partner Chat</div>
          <div style={{ fontSize: '12px', color: '#6b7280', marginBottom: '12px' }}>
            Creative partner, not autonomous agent. Every reply awaits your decision.
            {' '}Provider: <strong>{provider?.mode || 'unknown'}</strong>.
          </div>

          <div style={{ marginBottom: '12px' }}>
            <label style={{ fontSize: '12px', color: '#9ca3af', marginRight: '8px' }}>
              Project ID:
            </label>
            <input
              type="text"
              value={projectId}
              onChange={e => setProjectId(e.target.value)}
              placeholder="Open a project or enter Project ID"
              style={{
                padding: '6px 10px', background: 'rgba(0,0,0,0.4)',
                border: '1px solid rgba(139, 92, 246, 0.2)', borderRadius: '4px',
                color: '#e5e7eb', fontSize: '12px', fontFamily: 'monospace',
                width: '340px',
              }}
            />
            {!projectId.trim() && (
              <div style={{ fontSize: '12px', color: '#eab308', marginTop: '6px' }}>
                No active project selected. Open a project or enter a Project ID to scope AI Partner context.
              </div>
            )}
          </div>

          <div style={{
            minHeight: '200px', maxHeight: '400px', overflowY: 'auto',
            background: 'rgba(0,0,0,0.3)', padding: '12px',
            borderRadius: '6px', marginBottom: '12px',
            border: '1px solid rgba(255,255,255,0.05)',
          }}>
            {partnerMessages.length === 0 && (
              <div style={{ color: '#6b7280', fontSize: '12px', textAlign: 'center', padding: '20px' }}>
                No messages yet. Type below to start.
              </div>
            )}
            {partnerMessages.map((m, i) => (
              <div key={i} style={{
                marginBottom: '10px', padding: '8px 12px', borderRadius: '6px',
                background: m.role === 'user' ? 'rgba(59, 130, 246, 0.15)' : 'rgba(139, 92, 246, 0.15)',
                border: m.role === 'user' ? '1px solid rgba(59, 130, 246, 0.3)' : '1px solid rgba(139, 92, 246, 0.3)',
              }}>
                <div style={{ fontSize: '11px', color: '#9ca3af', marginBottom: '4px' }}>
                  {m.role === 'user' ? 'You' : 'AI Partner'}
                  {m.provider ? ` · ${m.provider}` : ''}
                  {m.status ? ` · ${m.status}` : ''}
                </div>
                <div style={{ fontSize: '13px', color: '#e5e7eb', whiteSpace: 'pre-wrap' }}>
                  {m.content}
                </div>
              </div>
            ))}
            {partnerLoading && (
              <div style={{ fontSize: '12px', color: '#8b5cf6' }}>AI Partner is thinking...</div>
            )}
          </div>

          <div style={{ display: 'flex', gap: '8px' }}>
            <input
              type="text"
              value={partnerInput}
              onChange={e => setPartnerInput(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendPartnerMessage(); } }}
              placeholder="Ask the AI Partner..."
              disabled={partnerLoading}
              style={{
                flex: 1, padding: '10px 14px', background: 'rgba(0,0,0,0.4)',
                border: '1px solid rgba(139, 92, 246, 0.2)', borderRadius: '6px',
                color: '#e5e7eb', fontSize: '13px',
              }}
            />
            <button
              onClick={sendPartnerMessage}
              disabled={partnerLoading || !partnerInput.trim()}
              style={{
                ...styles.btn,
                opacity: (partnerLoading || !partnerInput.trim()) ? 0.5 : 1,
              }}
            >
              Send
            </button>
          </div>
        </div>
      )}

      {tab === 'characters' && (
        <div style={styles.panel}>
          <div style={styles.sectionTitle}>Character DNA</div>
          <div style={{ fontSize: '12px', color: '#6b7280', marginBottom: '12px' }}>
            Character DNA drives AI generation context. Fields include canonical_prompt,
            negative_prompt, consistency_instructions, emotions, speech_style, references,
            abilities, weaknesses, accessories.
          </div>
          <div style={{ display: 'flex', gap: '8px', marginBottom: '12px', alignItems: 'center' }}>
            <label style={{ fontSize: '12px', color: '#9ca3af' }}>Project ID:</label>
            <input
              type="text"
              value={projectId}
              onChange={e => setProjectId(e.target.value)}
              style={{
                flex: 1, padding: '6px 10px', background: 'rgba(0,0,0,0.4)',
                border: '1px solid rgba(139, 92, 246, 0.2)', borderRadius: '4px',
                color: '#e5e7eb', fontSize: '12px', fontFamily: 'monospace',
              }}
            />
            <button style={{ ...styles.btn, opacity: projectId.trim() ? 1 : 0.5 }} onClick={loadCharacters} disabled={!projectId.trim()}>Load Characters</button>
          </div>
          {!projectId.trim() ? (
            <div style={{ fontSize: '12px', color: '#eab308' }}>
              No active project selected. Open a project or enter a Project ID above.
            </div>
          ) : characters.length === 0 && (
            <div style={{ fontSize: '12px', color: '#6b7280' }}>
              No characters loaded yet. Click "Load Characters" above.
            </div>
          )}
          {characters.map((c: any, i: number) => (
            <div key={String(c.id || i)} style={styles.roleCard}
              onClick={() => loadCharacterDetail(String(c.id || ''))}>
              <div style={{ fontSize: '14px', fontWeight: 600, color: '#e5e7eb' }}>
                {String(c.name || c.id || 'unnamed')}
              </div>
              <div style={{ fontSize: '11px', color: '#9ca3af' }}>
                id: {String(c.id || '')}
              </div>
            </div>
          ))}
          {selectedCharacter && (
            <div style={{ ...styles.card, marginTop: '16px', borderColor: 'rgba(139, 92, 246, 0.3)' }}>
              <div style={{ fontSize: '15px', fontWeight: 600, marginBottom: '8px', color: '#e5e7eb' }}>
                {String(selectedCharacter.name || selectedCharacter.id || 'character')}
              </div>
              <pre style={{ ...styles.pre, maxHeight: '300px', overflow: 'auto' }}>
                {JSON.stringify(selectedCharacter, null, 2)}
              </pre>
              <div style={{ marginTop: '12px' }}>
                <button style={styles.btn}
                  onClick={() => loadCharacterImpact(String(selectedCharacter.id || ''))}>
                  Show Change Impact
                </button>
              </div>
              {characterImpact && (
                <div style={{ marginTop: '12px' }}>
                  <div style={{ fontSize: '13px', fontWeight: 600, marginBottom: '4px', color: '#e5e7eb' }}>
                    Change Impact:
                  </div>
                  <pre style={{ ...styles.pre, maxHeight: '250px', overflow: 'auto' }}>
                    {JSON.stringify(characterImpact, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'length' && (
        <div style={styles.panel}>
          <div style={styles.sectionTitle}>AI Length Reasoning</div>
          <div style={{ fontSize: '12px', color: '#9ca3af', marginBottom: '18px' }}>
            Deterministic analysis always runs. AI reasoning is advisory and never changes story data automatically.
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 180px 180px', gap: '12px', marginBottom: '14px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '12px', color: '#9ca3af', marginBottom: '6px' }}>
                Project ID
              </label>
              <input
                value={projectId}
                onChange={e => setProjectId(e.target.value)}
                style={{ width: '100%', boxSizing: 'border-box', padding: '9px', background: '#111118', color: '#e5e7eb', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '6px' }}
              />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '12px', color: '#9ca3af', marginBottom: '6px' }}>
                Target minutes
              </label>
              <input
                type="number"
                min="0.1"
                step="0.1"
                value={lengthTargetDuration}
                onChange={e => setLengthTargetDuration(Number(e.target.value))}
                style={{ width: '100%', boxSizing: 'border-box', padding: '9px', background: '#111118', color: '#e5e7eb', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '6px' }}
              />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '12px', color: '#9ca3af', marginBottom: '6px' }}>
                Estimated scenes
              </label>
              <input
                type="number"
                min="0"
                value={lengthEstimatedScenes}
                onChange={e => setLengthEstimatedScenes(e.target.value)}
                placeholder="Optional"
                style={{ width: '100%', boxSizing: 'border-box', padding: '9px', background: '#111118', color: '#e5e7eb', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '6px' }}
              />
            </div>
          </div>

          <label style={{ display: 'block', fontSize: '12px', color: '#9ca3af', marginBottom: '6px' }}>
            Idea / story material
          </label>
          <textarea
            value={lengthIdea}
            onChange={e => setLengthIdea(e.target.value)}
            rows={6}
            placeholder="Describe the story or material you want to size..."
            style={{ width: '100%', boxSizing: 'border-box', padding: '12px', background: '#111118', color: '#e5e7eb', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '6px', resize: 'vertical', marginBottom: '14px' }}
          />

          <button style={styles.btn} onClick={analyzeLength} disabled={lengthLoading}>
            {lengthLoading ? 'Analyzing...' : 'Analyze Length'}
          </button>

          {lengthError && (
            <div style={{ ...styles.card, marginTop: '16px', color: '#f87171' }}>
              {lengthError}
            </div>
          )}

          {lengthResult && (
            <div style={{ marginTop: '18px' }}>
              <div style={styles.card}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
                  <strong style={{ fontSize: '18px' }}>{lengthResult.verdict}</strong>
                  <span style={styles.badge(lengthResult.verdict === 'balanced' ? 'ok' : 'warn')}>
                    {lengthResult.ai_status || 'deterministic'}
                  </span>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '10px', fontSize: '12px' }}>
                  <div><div style={{ color: '#6b7280' }}>Target</div><strong>{lengthResult.target_duration_minutes} min</strong></div>
                  <div><div style={{ color: '#6b7280' }}>Estimated</div><strong>{lengthResult.metrics?.current_estimated_minutes ?? 0} min</strong></div>
                  <div><div style={{ color: '#6b7280' }}>Recommended action</div><strong>{lengthResult.recommended_action}</strong></div>
                  <div><div style={{ color: '#6b7280' }}>Pacing</div><strong>{lengthResult.pacing_assessment}</strong></div>
                </div>
              </div>

              <div style={styles.card}>
                <div style={styles.sectionTitle}>Metrics</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '10px', fontSize: '12px' }}>
                  <div>Scenes: <strong>{lengthResult.metrics?.scene_count ?? lengthResult.estimated_scenes}</strong></div>
                  <div>Story words: <strong>{lengthResult.metrics?.story_word_count ?? 0}</strong></div>
                  <div>Dialogue words: <strong>{lengthResult.metrics?.dialogue_word_count ?? 0}</strong></div>
                  <div>Action words: <strong>{lengthResult.metrics?.action_word_count ?? 0}</strong></div>
                  <div>Shots: <strong>{lengthResult.metrics?.shot_count ?? 0}</strong></div>
                  <div>Scene density: <strong>{lengthResult.metrics?.scene_density ?? 0}</strong></div>
                </div>
              </div>

              <div style={styles.card}>
                <div style={styles.sectionTitle}>Recommendations</div>
                <ul style={{ margin: 0, paddingLeft: '20px', color: '#d1d5db', fontSize: '13px', lineHeight: 1.7 }}>
                  {(lengthResult.recommendations || []).map((item: string, index: number) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
                <div style={{ marginTop: '12px', fontSize: '12px', color: '#9ca3af' }}>
                  {lengthResult.note}
                </div>
              </div>

              <div style={{ ...styles.card, border: '1px solid rgba(234,179,8,0.25)', color: '#eab308', fontSize: '12px' }}>
                Approval required — no story data was modified.
              </div>

              {lengthResult.manual_prompt && (
                <div style={styles.card}>
                  <div style={styles.sectionTitle}>Manual AI Prompt</div>
                  <div style={{ fontSize: '12px', color: '#9ca3af', marginBottom: '8px' }}>
                    Copy/paste this into DeepSeek Web, Gemini Web, or Google AI Studio.
                  </div>
                  <pre style={styles.pre}>{lengthResult.manual_prompt}</pre>
                </div>
              )}

              {lengthResult.ai_reasoning && (
                <div style={styles.card}>
                  <div style={styles.sectionTitle}>AI Reasoning</div>
                  <pre style={styles.pre}>
                    {typeof lengthResult.ai_reasoning === 'string'
                      ? lengthResult.ai_reasoning
                      : JSON.stringify(lengthResult.ai_reasoning, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'subtitles' && (
        <div style={styles.panel}>
          <div style={styles.sectionTitle}>Subtitles</div>
          <div style={{ fontSize: '12px', color: '#6b7280', marginBottom: '12px' }}>
            SRT generation and retrieval for shots. Select or enter a Shot ID to load or generate subtitles.
          </div>
          <div style={{ display: 'flex', gap: '8px', marginBottom: '12px', alignItems: 'center', flexWrap: 'wrap' }}>
            <label style={{ fontSize: '12px', color: '#9ca3af' }}>Shot ID:</label>
            <input
              type="text"
              value={subtitleShotId}
              onChange={e => setSubtitleShotId(e.target.value)}
              style={{
                flex: 1, minWidth: '280px', padding: '8px 10px',
                background: 'rgba(0,0,0,0.4)',
                border: '1px solid rgba(139, 92, 246, 0.2)', borderRadius: '4px',
                color: '#e5e7eb', fontSize: '12px', fontFamily: 'monospace',
              }}
            />
            <button style={{ ...styles.btn, opacity: (!subtitleShotId.trim() || subtitleLoading) ? 0.5 : 1 }} onClick={loadSubtitles} disabled={subtitleLoading || !subtitleShotId.trim()}>
              {subtitleLoading ? 'Loading...' : 'Get Subtitles'}
            </button>
            <button style={{ ...styles.btn, opacity: (!subtitleShotId.trim() || subtitleLoading) ? 0.5 : 1 }} onClick={generateSubtitles} disabled={subtitleLoading || !subtitleShotId.trim()}>
              {subtitleLoading ? 'Working...' : 'Generate SRT'}
            </button>
          </div>
          {!subtitleShotId.trim() && subtitles === null && (
            <div style={{ fontSize: '12px', color: '#eab308' }}>
              No shot selected. Enter a Shot ID above to load or generate SRT subtitles.
            </div>
          )}
          {subtitles !== null && (
            <div>
              <div style={{ fontSize: '13px', fontWeight: 600, marginBottom: '8px', color: '#e5e7eb' }}>
                Result:
              </div>
              <pre style={{ ...styles.pre, maxHeight: '400px', overflow: 'auto' }}>
                {typeof subtitles === 'string' ? subtitles : JSON.stringify(subtitles, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
