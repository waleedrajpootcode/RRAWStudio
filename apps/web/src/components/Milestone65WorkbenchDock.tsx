import React, { useEffect, useState } from "react";
import {
  m65Api,
  type AnimationTrack,
  type AudioRole,
  type AudioTrackRecord,
  type PipelineStage,
  type RenderJobRecord,
  type ShotPipelineBundle,
} from "../m65/milestone65";

interface Props {
  shotId: string;
  layerIds?: string[];
  playheadSec?: number;
  isPlaying?: boolean;
  onTogglePlay?: () => void;
  onSeekPlayhead?: (timeSec: number) => void;
  onAnimationConfigChange?: (cfg: {
    durationSec: number;
    fps: number;
    preset: AnimationTrack["preset"];
  }) => void;
  onPipelineUpdated?: (bundle: ShotPipelineBundle) => void;
}

const PRESETS: AnimationTrack["preset"][] = [
  "none",
  "ken-burns-in",
  "ken-burns-out",
  "drift-left",
  "drift-right",
  "parallax-float",
];

const STAGES: PipelineStage[] = [
  "draft",
  "ai_suggested",
  "user_edited",
  "approved",
  "ready",
  "rendering",
  "completed",
  "failed",
];

export const Milestone65WorkbenchDock: React.FC<Props> = ({
  shotId,
  layerIds = [],
  playheadSec = 0,
  isPlaying = false,
  onTogglePlay,
  onSeekPlayhead,
  onAnimationConfigChange,
  onPipelineUpdated,
}) => {
  const [durationSec, setDurationSec] = useState<number>(5);
  const [fps, setFps] = useState<number>(24);
  const [preset, setPreset] = useState<AnimationTrack["preset"]>("ken-burns-in");

  const [speaker, setSpeaker] = useState<string>("Narrator");
  const [dialogueText, setDialogueText] = useState<string>("");
  const [trackRole, setTrackRole] = useState<AudioRole>("dialogue");
  const [provider, setProvider] = useState<"edge-tts" | "piper">("edge-tts");
  const [voice, setVoice] = useState<string>("en-US-AriaNeural");
  const [audioTracks, setAudioTracks] = useState<AudioTrackRecord[]>([]);
  const [selectedAudioId, setSelectedAudioId] = useState<string>("");

  const [renders, setRenders] = useState<RenderJobRecord[]>([]);
  const [pipeline, setPipeline] = useState<ShotPipelineBundle | null>(null);
  const [simulateFailure, setSimulateFailure] = useState<boolean>(false);
  const [requireApproved, setRequireApproved] = useState<boolean>(true);
  const [statusMsg, setStatusMsg] = useState<string>("Idle");
  const [errorMsg, setErrorMsg] = useState<string>("");

  useEffect(() => {
    onAnimationConfigChange?.({ durationSec, fps, preset });
  }, [durationSec, fps, preset, onAnimationConfigChange]);

  async function refreshAll(targetShotId: string) {
    if (!targetShotId) {
      setPipeline(null);
      setAudioTracks([]);
      setRenders([]);
      return;
    }
    setErrorMsg("");
    try {
      const bundle = await m65Api.getShotPipeline(targetShotId);
      setPipeline(bundle);
      onPipelineUpdated?.(bundle);
      if (bundle.animation) {
        setDurationSec(Number(bundle.animation.duration_sec) || 5);
        setFps(Number(bundle.animation.fps) || 24);
        if (PRESETS.includes(bundle.animation.preset as AnimationTrack["preset"])) {
          setPreset(bundle.animation.preset as AnimationTrack["preset"]);
        }
      }
      setAudioTracks(bundle.audio_tracks || []);
      if ((bundle.audio_tracks || []).length > 0 && !selectedAudioId) {
        setSelectedAudioId(bundle.audio_tracks[0].id);
      }
      setRenders(bundle.render_jobs || []);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    setSelectedAudioId("");
    void refreshAll(shotId);
  }, [shotId]);

  async function handleStageChange(nextStage: PipelineStage) {
    if (!shotId) return;
    setErrorMsg("");
    setStatusMsg(`Setting stage -> ${nextStage}...`);
    try {
      await m65Api.setShotStage(shotId, nextStage);
      setStatusMsg(`Shot stage: ${nextStage}`);
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Stage update failed");
    }
  }

  async function handleSaveAnimation() {
    if (!shotId) return;
    setErrorMsg("");
    setStatusMsg("Saving 2.5D animation...");
    try {
      const tracks: AnimationTrack[] = (layerIds.length > 0 ? layerIds : ["stage"]).map(
        (id, idx) => ({
          id: `trk_${idx}`,
          layerId: id,
          label: id,
          preset,
          keyframes: [{ timeSec: 0 }, { timeSec: durationSec }],
        })
      );
      await m65Api.saveAnimation(shotId, {
        duration_sec: durationSec,
        fps,
        preset,
        keyframes: [{ timeSec: 0 }, { timeSec: durationSec }],
        tracks,
      });
      setStatusMsg("2.5D animation & timeline saved");
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Animation save failed");
    }
  }

  async function handleGenerateAudio() {
    if (!shotId || !dialogueText.trim()) return;
    setErrorMsg("");
    setStatusMsg("Generating audio...");
    try {
      const res = await m65Api.generateAudio({
        shot_id: shotId,
        speaker,
        text: dialogueText.trim(),
        provider,
        voice,
        track_role: trackRole,
      });
      setStatusMsg(`Audio ${res.status} (${res.id})`);
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Audio generation failed");
    }
  }

  async function handleImportAudio(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !shotId) return;
    setErrorMsg("");
    setStatusMsg("Importing audio...");
    try {
      await m65Api.importAudio(shotId, speaker, dialogueText || file.name, file, trackRole);
      setStatusMsg("Audio imported");
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Audio import failed");
    } finally {
      e.target.value = "";
    }
  }

  async function handleCreateRender() {
    if (!shotId) return;
    setErrorMsg("");
    setStatusMsg("Creating deterministic render job...");
    try {
      const job = await m65Api.createRender({
        shot_id: shotId,
        audio_track_id: selectedAudioId || undefined,
        fps,
        simulate_failure: simulateFailure,
        require_approved: requireApproved,
      });
      setStatusMsg(`Render ${job.status} (${job.id})`);
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Render create blocked/failed");
    }
  }

  async function handlePrepareRender(jobId: string) {
    setErrorMsg("");
    setStatusMsg(`Preparing / running ${jobId}...`);
    try {
      const updated = await m65Api.prepareRender(jobId);
      setStatusMsg(
        updated.status === "completed"
          ? `Render completed (${jobId})`
          : `Render ${updated.status}: ${updated.error_message || jobId}`
      );
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Render prepare failed");
    }
  }

  async function handleRetryRender(jobId: string) {
    setErrorMsg("");
    setStatusMsg(`Retrying ${jobId}...`);
    try {
      await m65Api.retryRender(jobId);
      setStatusMsg(`Render queued for retry (${jobId})`);
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Render retry failed");
    }
  }

  if (!shotId) {
    return (
      <section className="shot-composition-tray" aria-label="Production Pipeline">
        <p style={{ opacity: 0.78 }}>
          Select or create a persisted shot first to bind audio tracks, 2.5D motion presets, human approval, and deterministic render jobs.
        </p>
      </section>
    );
  }

  const stage = pipeline?.pipeline_stage ?? "draft";
  const readiness = pipeline?.readiness;
  const ctx = pipeline?.context;

  return (
    <section
      aria-label="M75 Production Pipeline"
      style={{
        padding: 12,
        border: "1px solid rgba(148,163,184,0.22)",
        borderRadius: 10,
        background: "rgba(11,16,32,0.78)",
        display: "grid",
        gap: 12,
        fontSize: 12,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
        <div>
          <strong>Production Pipeline Â· {ctx?.project?.name ?? "Project"} / {ctx?.scene?.title ?? "Scene"} / {ctx?.shot?.title || shotId.slice(0, 8)}</strong>
          <div style={{ opacity: 0.75, marginTop: 2 }}>
            Layers: {readiness?.visible_layers ?? layerIds.length} Â· Audio: {audioTracks.length} Â· FFmpeg: {readiness?.ffmpeg_status ?? "checking"}
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span className="shot-status-badge">{stage}</span>
          <span style={{ opacity: 0.85 }}>{statusMsg}</span>
        </div>
      </div>

      {errorMsg ? (
        <div role="alert" style={{ color: "#fca5a5", padding: "6px 8px", border: "1px solid rgba(248,113,113,0.35)", borderRadius: 6 }}>
          {errorMsg}
        </div>
      ) : null}

      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
        <span style={{ opacity: 0.75, marginRight: 4 }}>Approval Stage:</span>
        {(["draft", "ai_suggested", "user_edited", "approved", "ready"] as PipelineStage[]).map((st) => (
          <button
            key={st}
            type="button"
            className={stage === st ? "shot-primary-button shot-small-button" : "shot-secondary-button shot-small-button"}
            onClick={() => void handleStageChange(st)}
          >
            {st.replace("_", " ")}
          </button>
        ))}
        <select
          aria-label="All pipeline stages"
          value={stage}
          onChange={(e) => void handleStageChange(e.target.value as PipelineStage)}
        >
          {STAGES.map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </select>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <label>
          Duration (s){" "}
          <input
            type="number"
            step="0.5"
            min="0.5"
            value={durationSec}
            onChange={(e) => setDurationSec(Math.max(0.5, Number(e.target.value) || 5))}
            style={{ width: 72 }}
          />
        </label>
        <label>
          FPS{" "}
          <input
            type="number"
            min="1"
            max="120"
            value={fps}
            onChange={(e) => setFps(Math.max(1, Number(e.target.value) || 24))}
            style={{ width: 56 }}
          />
        </label>
        <label>
          2.5D Motion{" "}
          <select value={preset} onChange={(e) => setPreset(e.target.value as AnimationTrack["preset"])}>
            {PRESETS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="shot-secondary-button shot-small-button" onClick={() => onTogglePlay?.()}>
          {isPlaying ? "Pause" : "Play"}
        </button>
        <label style={{ flex: "1 1 160px" }}>
          Playhead {playheadSec.toFixed(1)}s{" "}
          <input
            type="range"
            min={0}
            max={durationSec}
            step={0.1}
            value={Math.min(playheadSec, durationSec)}
            onChange={(e) => onSeekPlayhead?.(Number(e.target.value))}
          />
        </label>
        <button type="button" className="shot-secondary-button shot-small-button" onClick={() => void handleSaveAnimation()}>
          Save 2.5D Animation
        </button>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <select value={trackRole} onChange={(e) => setTrackRole(e.target.value as AudioRole)}>
          <option value="dialogue">dialogue</option>
          <option value="music">music</option>
          <option value="sfx">sfx</option>
        </select>
        <input
          type="text"
          placeholder="Speaker"
          value={speaker}
          onChange={(e) => setSpeaker(e.target.value)}
          style={{ width: 92 }}
        />
        <input
          type="text"
          placeholder="Dialogue / cue line"
          value={dialogueText}
          onChange={(e) => setDialogueText(e.target.value)}
          style={{ flex: "1 1 190px" }}
        />
        <select value={provider} onChange={(e) => setProvider(e.target.value as "edge-tts" | "piper")}>
          <option value="edge-tts">edge-tts</option>
          <option value="piper">piper</option>
        </select>
        <input
          type="text"
          value={voice}
          onChange={(e) => setVoice(e.target.value)}
          style={{ width: 135 }}
        />
        <button type="button" className="shot-secondary-button shot-small-button" onClick={() => void handleGenerateAudio()}>
          Generate Voice
        </button>
        <label style={{ cursor: "pointer" }}>
          Import Audio{" "}
          <input type="file" accept="audio/*" onChange={(e) => void handleImportAudio(e)} />
        </label>
        <select value={selectedAudioId} onChange={(e) => setSelectedAudioId(e.target.value)}>
          <option value="">Auto / All generated audio ({audioTracks.length})</option>
          {audioTracks.map((a) => (
            <option key={a.id} value={a.id}>
              [{a.track_role || "dialogue"}] {a.speaker}: {a.status} ({a.provider})
            </option>
          ))}
        </select>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
        <label>
          <input
            type="checkbox"
            checked={requireApproved}
            onChange={(e) => setRequireApproved(e.target.checked)}
          />{" "}
          Require Approved/Ready
        </label>
        <label>
          <input
            type="checkbox"
            checked={simulateFailure}
            onChange={(e) => setSimulateFailure(e.target.checked)}
          />{" "}
          Simulate failure
        </label>
        <button type="button" className="shot-primary-button shot-small-button" onClick={() => void handleCreateRender()}>
          Create Render Job
        </button>
        {renders.slice(0, 4).map((job) => (
          <span key={job.id} style={{ display: "inline-flex", gap: 6, alignItems: "center", padding: "3px 8px", border: "1px solid rgba(148,163,184,0.22)", borderRadius: 6 }}>
            <code>{job.id.slice(0, 10)} Â· {job.status} (att:{job.attempts})</code>
            {job.status === "pending" ? (
              <button type="button" className="shot-secondary-button shot-small-button" onClick={() => void handlePrepareRender(job.id)}>
                Prepare / Render
              </button>
            ) : null}
            {job.status === "failed" ? (
              <button type="button" className="shot-secondary-button shot-small-button" onClick={() => void handleRetryRender(job.id)}>
                Retry
              </button>
            ) : null}
          </span>
        ))}
      </div>

      {renders[0]?.error_message ? (
        <div style={{ opacity: 0.85, color: "#fbbf24" }}>
          Latest Render Status: {renders[0].error_message}
        </div>
      ) : null}
    </section>
  );
};
