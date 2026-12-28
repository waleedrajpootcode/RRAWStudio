export type RenderStatus = "pending" | "processing" | "completed" | "failed";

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

export const m65Api = {
  async health() {
    const r = await fetch("/api/m65/health");
    if (!r.ok) throw new Error(`Health failed: ${r.status}`);
    return r.json();
  },
  async listAudio(shotId: string): Promise<AudioTrackRecord[]> {
    const r = await fetch(`/api/m65/audio/${encodeURIComponent(shotId)}`);
    if (!r.ok) throw new Error(`Audio list failed: ${r.status}`);
    return r.json();
  },
  async generateAudio(payload: { shot_id: string; speaker: string; text: string; provider: string; voice: string }) {
    const r = await fetch("/api/m65/audio/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw new Error(`Audio generate failed: ${r.status}`);
    return r.json();
  },
  async importAudio(shotId: string, speaker: string, text: string, file: File) {
    const fd = new FormData();
    fd.append("shot_id", shotId);
    fd.append("speaker", speaker);
    fd.append("text", text);
    fd.append("file", file);
    const r = await fetch("/api/m65/audio/import", { method: "POST", body: fd });
    if (!r.ok) throw new Error(`Audio import failed: ${r.status}`);
    return r.json();
  },
    async getAnimation(shotId: string) {
    const r = await fetch(`/api/m65/shots/${encodeURIComponent(shotId)}/animation`);
    if (!r.ok) throw new Error(`Get animation failed: ${r.status}`);
    return r.json();
  },
  async saveAnimation(shotId: string, payload: { duration_sec: number; fps: number; preset: string; keyframes: Keyframe[]; tracks: AnimationTrack[] }) {
    const r = await fetch(`/api/m65/shots/${encodeURIComponent(shotId)}/animation`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw new Error(`Save animation failed: ${r.status}`);
    return r.json();
  },
  async listRenders(shotId: string): Promise<RenderJobRecord[]> {
    const r = await fetch(`/api/m65/renders/${encodeURIComponent(shotId)}`);
    if (!r.ok) throw new Error(`Render list failed: ${r.status}`);
    return r.json();
  },
  async createRender(payload: { shot_id: string; audio_track_id?: string; width?: number; height?: number; fps?: number; simulate_failure?: boolean }) {
    const r = await fetch("/api/m65/renders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw new Error(`Create render failed: ${r.status}`);
    return r.json();
  },
  async prepareRender(jobId: string) {
    const r = await fetch(`/api/m65/renders/${encodeURIComponent(jobId)}/prepare`, { method: "POST" });
    if (!r.ok) throw new Error(`Prepare render failed: ${r.status}`);
    return r.json();
  },
  async retryRender(jobId: string) {
    const r = await fetch(`/api/m65/renders/${encodeURIComponent(jobId)}/retry`, { method: "POST" });
    if (!r.ok) throw new Error(`Retry render failed: ${r.status}`);
    return r.json();
  },
};


