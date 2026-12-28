export type RenderStatus = "pending" | "processing" | "completed" | "failed";
export type AudioRole = "dialogue" | "music" | "sfx";
export type PipelineStage =
  | "draft"
  | "ai_suggested"
  | "user_edited"
  | "approved"
  | "ready"
  | "rendering"
  | "completed"
  | "failed";

const API_BASE = "http://127.0.0.1:8001";

export interface Keyframe {
  timeSec: number;
  x?: number;
  y?: number;
  scale?: number;
  rotation?: number;
  opacity?: number;
  parallax?: number;
}

export interface AnimationTrack {
  id: string;
  layerId: string;
  label: string;
  preset: "none" | "ken-burns-in" | "ken-burns-out" | "drift-left" | "drift-right" | "parallax-float";
  keyframes: Keyframe[];
}

export interface AudioTrackRecord {
  id: string;
  shot_id: string;
  speaker: string;
  text: string;
  provider: "edge-tts" | "piper" | "manual";
  voice: string;
  track_role?: AudioRole;
  subtitle_json?: string;
  subtitles?: Array<{ index: number; speaker: string; text: string; start_sec: number; role?: string }>;
  file_path?: string | null;
  source_type: string;
  status: string;
  error_message?: string | null;
}

export interface RenderJobRecord {
  id: string;
  shot_id: string;
  status: RenderStatus;
  attempts: number;
  output_path?: string | null;
  error_message?: string | null;
  ffmpeg_args_json?: string;
  ffmpeg_status?: string;
  plan_json?: string;
  plan_path?: string;
}

export interface ShotPipelineBundle {
  shot: Record<string, unknown> & { id: string; title?: string; status?: string; pipeline_stage?: PipelineStage };
  pipeline_stage: PipelineStage;
  context: {
    project: { id: string; name: string } | null;
    story: { id: string; status: string } | null;
    episode: { id: string; episode_number: number; title: string } | null;
    chapter: { id: string; chapter_number: number; title: string } | null;
    scene: { id: string; scene_number: number; title: string } | null;
    shot: { id: string; shot_number: number; title: string; status: string };
  };
  layers: Array<Record<string, unknown>>;
  audio_tracks: AudioTrackRecord[];
  animation: { shot_id: string; duration_sec: number; fps: number; preset: string; keyframes: Keyframe[]; tracks: AnimationTrack[] };
  render_jobs: RenderJobRecord[];
  ffmpeg: { available: boolean; path?: string | null; version?: string; status?: string };
  readiness: {
    has_context: boolean;
    has_layers: boolean;
    visible_layers: number;
    missing_assets: number;
    has_audio: boolean;
    has_animation: boolean;
    is_approved_or_ready: boolean;
    ffmpeg_available: boolean;
    ffmpeg_status: string;
    can_prepare_plan: boolean;
    can_render_mp4: boolean;
  };
}

export function evaluateLayerAtTime(track: AnimationTrack, tSec: number, durationSec: number) {
  const clamped = Math.max(0, Math.min(tSec, durationSec));
  const progress = durationSec > 0 ? clamped / durationSec : 0;
  switch (track.preset) {
    case "ken-burns-in":
      return { scale: 1 + progress * 0.14, x: progress * -18, y: progress * -10, opacity: 1, rotation: 0 };
    case "ken-burns-out":
      return { scale: 1.14 - progress * 0.14, x: (1 - progress) * -18, y: 0, opacity: 1, rotation: 0 };
    case "drift-left":
      return { scale: 1.05, x: (0.5 - progress) * 48, y: 0, opacity: 1, rotation: 0 };
    case "drift-right":
      return { scale: 1.05, x: (progress - 0.5) * 48, y: 0, opacity: 1, rotation: 0 };
    case "parallax-float":
      return { scale: 1.04, x: 0, y: Math.sin(progress * Math.PI * 2) * 8, opacity: 1, rotation: 0 };
    default:
      return { scale: 1, x: 0, y: 0, opacity: 1, rotation: 0 };
  }
}

async function readApiError(r: Response, prefix: string): Promise<Error> {
  try {
    const j = (await r.json()) as { detail?: string };
    if (j?.detail) return new Error(`${prefix}: ${j.detail}`);
  } catch {
    // ignore
  }
  return new Error(`${prefix}: ${r.status}`);
}

export const m65Api = {
  async health() {
    const r = await fetch(`${API_BASE}/api/m65/health`);
    if (!r.ok) throw await readApiError(r, "Health failed");
    return r.json();
  },
  async getShotPipeline(shotId: string): Promise<ShotPipelineBundle> {
    const r = await fetch(`${API_BASE}/api/m65/shots/${encodeURIComponent(shotId)}/pipeline`);
    if (!r.ok) throw await readApiError(r, "Pipeline load failed");
    return r.json();
  },
  async setShotStage(shotId: string, stage: PipelineStage) {
    const r = await fetch(`${API_BASE}/api/m65/shots/${encodeURIComponent(shotId)}/stage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stage }),
    });
    if (!r.ok) throw await readApiError(r, "Stage update failed");
    return r.json();
  },
  async listAudio(shotId: string): Promise<AudioTrackRecord[]> {
    const r = await fetch(`${API_BASE}/api/m65/audio/${encodeURIComponent(shotId)}`);
    if (!r.ok) throw await readApiError(r, "Audio list failed");
    return r.json();
  },
  async generateAudio(payload: { shot_id: string; speaker: string; text: string; provider: string; voice: string; track_role?: AudioRole }) {
    const r = await fetch(`${API_BASE}/api/m65/audio/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw await readApiError(r, "Audio generate failed");
    return r.json();
  },
  async importAudio(shotId: string, speaker: string, text: string, file: File, trackRole: AudioRole = "dialogue") {
    const fd = new FormData();
    fd.append("shot_id", shotId);
    fd.append("speaker", speaker);
    fd.append("text", text);
    fd.append("track_role", trackRole);
    fd.append("file", file);
    const r = await fetch(`${API_BASE}/api/m65/audio/import`, { method: "POST", body: fd });
    if (!r.ok) throw await readApiError(r, "Audio import failed");
    return r.json();
  },
  async getAnimation(shotId: string) {
    const r = await fetch(`${API_BASE}/api/m65/shots/${encodeURIComponent(shotId)}/animation`);
    if (!r.ok) throw await readApiError(r, "Get animation failed");
    return r.json();
  },
  async saveAnimation(shotId: string, payload: { duration_sec: number; fps: number; preset: string; keyframes: Keyframe[]; tracks: AnimationTrack[] }) {
    const r = await fetch(`${API_BASE}/api/m65/shots/${encodeURIComponent(shotId)}/animation`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw await readApiError(r, "Save animation failed");
    return r.json();
  },
  async listRenders(shotId: string): Promise<RenderJobRecord[]> {
    const r = await fetch(`${API_BASE}/api/m65/renders/${encodeURIComponent(shotId)}`);
    if (!r.ok) throw await readApiError(r, "Render list failed");
    return r.json();
  },
  async createRender(payload: { shot_id: string; audio_track_id?: string; width?: number; height?: number; fps?: number; simulate_failure?: boolean; require_approved?: boolean }) {
    const r = await fetch(`${API_BASE}/api/m65/renders`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw await readApiError(r, "Create render failed");
    return r.json();
  },
  async prepareRender(jobId: string): Promise<RenderJobRecord> {
    const r = await fetch(`${API_BASE}/api/m65/renders/${encodeURIComponent(jobId)}/prepare`, { method: "POST" });
    if (!r.ok) throw await readApiError(r, "Prepare render failed");
    return r.json();
  },
  async retryRender(jobId: string): Promise<RenderJobRecord> {
    const r = await fetch(`${API_BASE}/api/m65/renders/${encodeURIComponent(jobId)}/retry`, { method: "POST" });
    if (!r.ok) throw await readApiError(r, "Retry render failed");
    return r.json();
  },
};
