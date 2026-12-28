import React, { useEffect, useState } from "react";
import {
  m65Api,
  type AnimationTrack,
  type AudioTrackRecord,
  type RenderJobRecord,
} from "../m65/milestone65";

interface Props {
  shotId: string;
  layerIds?: string[];
  onPreviewStateChange?: (state: {
    durationSec: number;
    fps: number;
    preset: AnimationTrack["preset"];
    playheadSec: number;
    isPlaying: boolean;
  }) => void;
}

const PRESETS: AnimationTrack["preset"][] = [
  "none",
  "ken-burns-in",
  "ken-burns-out",
  "drift-left",
  "drift-right",
  "parallax-float",
];

export const Milestone65WorkbenchDock: React.FC<Props> = ({
  shotId,
  layerIds = [],
  onPreviewStateChange,
}) => {
  const [durationSec, setDurationSec] = useState<number>(5);
  const [fps, setFps] = useState<number>(24);
  const [preset, setPreset] = useState<AnimationTrack["preset"]>("ken-burns-in");
  const [playheadSec, setPlayheadSec] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);

  const [speaker, setSpeaker] = useState<string>("Narrator");
  const [dialogueText, setDialogueText] = useState<string>("");
  const [provider, setProvider] = useState<"edge-tts" | "piper">("edge-tts");
  const [voice, setVoice] = useState<string>("en-US-AriaNeural");
  const [audioTracks, setAudioTracks] = useState<AudioTrackRecord[]>([]);
  const [selectedAudioId, setSelectedAudioId] = useState<string>("");

  const [renders, setRenders] = useState<RenderJobRecord[]>([]);
  const [simulateFailure, setSimulateFailure] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string>("Idle");
  const [errorMsg, setErrorMsg] = useState<string>("");

  useEffect(() => {
    onPreviewStateChange?.({ durationSec, fps, preset, playheadSec, isPlaying });
  }, [durationSec, fps, preset, playheadSec, isPlaying, onPreviewStateChange]);

  useEffect(() => {
    if (!isPlaying) return;
    const timer = window.setInterval(() => {
      setPlayheadSec((prev) => (prev + 0.1 >= durationSec ? 0 : Number((prev + 0.1).toFixed(2))));
    }, 100);
    return () => window.clearInterval(timer);
  }, [isPlaying, durationSec]);

  async function refreshAll(targetShotId: string) {
    if (!targetShotId) return;
    setErrorMsg("");
    try {
      const [anim, aud, rnd] = await Promise.all([
        m65Api.getAnimation(targetShotId).catch(() => null),
        m65Api.listAudio(targetShotId).catch(() => []),
        m65Api.listRenders(targetShotId).catch(() => []),
      ]);
      if (anim) {
        setDurationSec(Number(anim.duration_sec) || 5);
        setFps(Number(anim.fps) || 24);
        if (PRESETS.includes(anim.preset as AnimationTrack["preset"])) {
          setPreset(anim.preset as AnimationTrack["preset"]);
        }
      }
      setAudioTracks(aud);
      if (aud.length > 0 && !selectedAudioId) {
        setSelectedAudioId(aud[0].id);
      }
      setRenders(rnd);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    void refreshAll(shotId);
  }, [shotId]);

  async function handleSaveAnimation() {
    if (!shotId) return;
    setErrorMsg("");
    setStatusMsg("Saving animation...");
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
      setStatusMsg("Animation & timeline saved");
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
      await m65Api.importAudio(shotId, speaker, dialogueText || file.name, file);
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
    setStatusMsg("Creating render job...");
    try {
      const job = await m65Api.createRender({
        shot_id: shotId,
        audio_track_id: selectedAudioId || undefined,
        fps,
        simulate_failure: simulateFailure,
      });
      setStatusMsg(`Render ${job.status} (${job.id})`);
      await refreshAll(shotId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatusMsg("Render create failed");
    }
  }

  async function handlePrepareRender(jobId: string) {
    setErrorMsg("");
    setStatusMsg(`Preparing ${jobId}...`);
    try {
      await m65Api.prepareRender(jobId);
      setStatusMsg(`Render prepared (${jobId})`);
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

  return (
    <section
      aria-label="M65 Production Pipeline"
      style={{
        marginTop: 12,
        padding: 12,
        border: "1px solid rgba(148,163,184,0.28)",
        borderRadius: 8,
        background: "rgba(15,23,42,0.72)",
        display: "grid",
        gap: 10,
        fontSize: 12,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <strong>M65 Production Pipeline (Shot: {shotId || "none"})</strong>
        <span style={{ opacity: 0.85 }}>{statusMsg}</span>
      </div>

      {errorMsg ? (
        <div role="alert" style={{ color: "#fca5a5" }}>
          {errorMsg}
        </div>
      ) : null}

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <label>
          Duration (s){" "}
          <input
            type="number"
            step="0.5"
            min="0.5"
            value={durationSec}
            onChange={(e) => setDurationSec(Math.max(0.5, Number(e.target.value) || 5))}
            style={{ width: 64 }}
          />
        </label>
        <label>
          FPS{" "}
          <input
            type="number"
            min="1"
            max="60"
            value={fps}
            onChange={(e) => setFps(Math.max(1, Number(e.target.value) || 24))}
            style={{ width: 56 }}
          />
        </label>
        <label>
          Motion{" "}
          <select value={preset} onChange={(e) => setPreset(e.target.value as AnimationTrack["preset"])}>
            {PRESETS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => setIsPlaying((p) => !p)}>
          {isPlaying ? "Pause" : "Play"}
        </button>
        <label style={{ flex: "1 1 160px" }}>
          Playhead {playheadSec.toFixed(1)}s{" "}
          <input
            type="range"
            min={0}
            max={durationSec}
            step={0.1}
            value={playheadSec}
            onChange={(e) => {
              setIsPlaying(false);
              setPlayheadSec(Number(e.target.value));
            }}
          />
        </label>
        <button type="button" onClick={() => void handleSaveAnimation()}>
          Save Animation
        </button>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <input
          type="text"
          placeholder="Speaker"
          value={speaker}
          onChange={(e) => setSpeaker(e.target.value)}
          style={{ width: 96 }}
        />
        <input
          type="text"
          placeholder="Dialogue / narration line"
          value={dialogueText}
          onChange={(e) => setDialogueText(e.target.value)}
          style={{ flex: "1 1 200px" }}
        />
        <select value={provider} onChange={(e) => setProvider(e.target.value as "edge-tts" | "piper")}>
          <option value="edge-tts">edge-tts</option>
          <option value="piper">piper</option>
        </select>
        <input
          type="text"
          value={voice}
          onChange={(e) => setVoice(e.target.value)}
          style={{ width: 140 }}
        />
        <button type="button" onClick={() => void handleGenerateAudio()}>
          Generate Voice
        </button>
        <label>
          Import Audio{" "}
          <input type="file" accept="audio/*" onChange={(e) => void handleImportAudio(e)} />
        </label>
        <select value={selectedAudioId} onChange={(e) => setSelectedAudioId(e.target.value)}>
          <option value="">No audio attached</option>
          {audioTracks.map((a) => (
            <option key={a.id} value={a.id}>
              {a.speaker}: {a.status} ({a.provider})
            </option>
          ))}
        </select>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <label>
          <input
            type="checkbox"
            checked={simulateFailure}
            onChange={(e) => setSimulateFailure(e.target.checked)}
          />{" "}
          Simulate failure
        </label>
        <button type="button" onClick={() => void handleCreateRender()}>
          Create Render Job
        </button>
        {renders.slice(0, 3).map((job) => (
          <span key={job.id} style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
            <code>{job.id.slice(0, 10)}:{job.status}</code>
            {job.status === "pending" ? (
              <button type="button" onClick={() => void handlePrepareRender(job.id)}>
                Prepare
              </button>
            ) : null}
            {job.status === "failed" ? (
              <button type="button" onClick={() => void handleRetryRender(job.id)}>
                Retry
              </button>
            ) : null}
          </span>
        ))}
      </div>
    </section>
  );
};
