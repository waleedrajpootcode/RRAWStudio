import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useProject } from "../app/ProjectContext";
import {
  createShot,
  getShots,
  updateShot,
  type Shot,
  type ShotDraft,
} from "../api/shots";
import {
  getEpisodes,
  getChapters,
  getScenes,
  type Episode,
  type Chapter,
  type Scene,
} from "../api/episodes";
import {
  addShotLayer,
  type CreateShotLayerInput,
  fetchShotLayers,
  type PatchShotLayerInput,
  removeShotLayer,
  type ShotLayer,
  updateShotLayer,
} from "../api/shotLayers";
import { ApiHttpError, fetchProjectAssets, type AssetRecord } from "../api/assets";
import { AssetLibraryPanel } from "../components/AssetLibraryPanel";
import { ShotLayerStackPanel } from "../components/ShotLayerStackPanel";
import CompositionStage25D from "../components/CompositionStage25D";
import "./ShotStudioPage.css";
import { Milestone65WorkbenchDock } from "../components/Milestone65WorkbenchDock";
import type { AnimationTrack, PipelineStage, ShotPipelineBundle } from "../m65/milestone65";

type BottomTab = "assets" | "layers" | "composition" | "pipeline";
type InspectorSectionKey =
  | "shot"
  | "camera"
  | "performance"
  | "visual"
  | "audio"
  | "render";

const emptyShot: ShotDraft = {
  shot_number: 1,
  title: "",
  duration: 4,
  camera: "",
  composition: "",
  characters: "",
  poses: "",
  emotion: "",
  dialogue: "",
  background: "",
  midground: "",
  foreground: "",
  effects: "",
  lighting: "",
  motion: "",
  transition: "",
  music: "",
  sfx: "",
  render_settings: "",
  status: "draft",
};

function draftFromShot(shot: Shot): ShotDraft {
  return {
    shot_number: shot.shot_number,
    title: shot.title,
    duration: shot.duration,
    camera: shot.camera,
    composition: shot.composition,
    characters: shot.characters,
    poses: shot.poses,
    emotion: shot.emotion,
    dialogue: shot.dialogue,
    background: shot.background,
    midground: shot.midground,
    foreground: shot.foreground,
    effects: shot.effects,
    lighting: shot.lighting,
    motion: shot.motion,
    transition: shot.transition,
    music: shot.music,
    sfx: shot.sfx,
    render_settings: shot.render_settings,
    status: shot.status,
  };
}

export default function ShotStudioPage() {
  const { project } = useProject();

  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [shots, setShots] = useState<Shot[]>([]);
  const [shotLayers, setShotLayers] = useState<ShotLayer[]>([]);
  const [projectAssets, setProjectAssets] = useState<AssetRecord[]>([]);
  const [layersLoading, setLayersLoading] = useState(false);
  const [layersError, setLayersError] = useState<string | null>(null);
  const [selectedLayerId, setSelectedLayerId] = useState<string | null>(null);

  const [selectedEpisodeId, setSelectedEpisodeId] = useState("");
  const [selectedChapterId, setSelectedChapterId] = useState("");
  const [selectedSceneId, setSelectedSceneId] = useState("");
  const [selectedShotId, setSelectedShotId] = useState("");
  const [selectedAsset, setSelectedAsset] = useState<AssetRecord | null>(null);
  const [preferredAssetId, setPreferredAssetId] = useState<string | null>(null);
  const [preferredRequestKey, setPreferredRequestKey] = useState(0);
  const [assetsReloadToken, setAssetsReloadToken] = useState(0);
  const [layersReloadToken, setLayersReloadToken] = useState(0);

  const [draft, setDraft] = useState<ShotDraft>(emptyShot);
  const [baselineDraft, setBaselineDraft] = useState<ShotDraft>(emptyShot);
  const [loading, setLoading] = useState(true);
  const [shotsLoading, setShotsLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const [bottomTab, setBottomTab] = useState<BottomTab>("layers");
  const [motionPreset, setMotionPreset] = useState<AnimationTrack["preset"]>("none");
  const [previewDurationSec, setPreviewDurationSec] = useState<number>(5);
  const [previewFps, setPreviewFps] = useState<number>(24);
  const [playheadSec, setPlayheadSec] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [pipelineBundle, setPipelineBundle] = useState<ShotPipelineBundle | null>(null);

  useEffect(() => {
    if (!isPlaying) return;
    const timer = window.setInterval(() => {
      setPlayheadSec((prev) =>
        prev + 0.1 >= previewDurationSec ? 0 : Number((prev + 0.1).toFixed(2))
      );
    }, 100);
    return () => window.clearInterval(timer);
  }, [isPlaying, previewDurationSec]);

  useEffect(() => {
    setIsPlaying(false);
    setPlayheadSec(0);
    if (!selectedShotId) {
      setPipelineBundle(null);
    }
  }, [selectedShotId]);

  const handleAnimConfigChange = useCallback(
    (cfg: { durationSec: number; fps: number; preset: AnimationTrack["preset"] }) => {
      setPreviewDurationSec(cfg.durationSec);
      setPreviewFps(cfg.fps);
      setMotionPreset(cfg.preset);
    },
    []
  );

  const handlePipelineUpdated = useCallback((bundle: ShotPipelineBundle) => {
    setPipelineBundle(bundle);
    const nextStage = bundle.pipeline_stage;
    const nextStatus: Shot["status"] =
      nextStage === "approved" || nextStage === "ready" || nextStage === "rendering" || nextStage === "completed"
        ? "approved"
        : "draft";
    setShots((prev) =>
      prev.map((sh) =>
        sh.id === bundle.shot.id
          ? { ...sh, status: nextStatus, pipeline_stage: nextStage }
          : sh
      )
    );
  }, []);
  const [openSections, setOpenSections] = useState<Record<InspectorSectionKey, boolean>>({
    shot: true,
    camera: true,
    performance: false,
    visual: true,
    audio: false,
    render: false,
  });

  useEffect(() => {
    if (!project?.id) return;

    let cancelled = false;
    setLoading(true);
    setError("");
    setEpisodes([]);
    setChapters([]);
    setScenes([]);
    setShots([]);
    setShotLayers([]);
    setSelectedEpisodeId("");
    setSelectedChapterId("");
    setSelectedSceneId("");
    setSelectedShotId("");
    setSelectedLayerId(null);

    getEpisodes(project.id)
      .then((items) => {
        if (cancelled) return;
        setEpisodes(items);
        setSelectedEpisodeId(items[0]?.id ?? "");
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Unable to load episodes.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [project?.id]);

  useEffect(() => {
    setChapters([]);
    setSelectedChapterId("");
    setScenes([]);
    setSelectedSceneId("");
    setShots([]);
    setSelectedShotId("");
    setShotLayers([]);
    setSelectedLayerId(null);

    if (!selectedEpisodeId) return;

    let cancelled = false;
    getChapters(selectedEpisodeId)
      .then((items) => {
        if (cancelled) return;
        setChapters(items);
        setSelectedChapterId(items[0]?.id ?? "");
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Unable to load chapters.");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedEpisodeId]);

  useEffect(() => {
    setScenes([]);
    setSelectedSceneId("");
    setShots([]);
    setSelectedShotId("");
    setShotLayers([]);
    setSelectedLayerId(null);

    if (!selectedChapterId) return;

    let cancelled = false;
    getScenes(selectedChapterId)
      .then((items) => {
        if (cancelled) return;
        setScenes(items);
        setSelectedSceneId(items[0]?.id ?? "");
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Unable to load scenes.");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedChapterId]);

  useEffect(() => {
    setShots([]);
    setSelectedShotId("");
    setShotLayers([]);
    setSelectedLayerId(null);
    setDraft(emptyShot);
    setBaselineDraft(emptyShot);

    if (!selectedSceneId) return;

    let cancelled = false;
    setShotsLoading(true);
    setError("");

    getShots(selectedSceneId)
      .then((items) => {
        if (cancelled) return;
        setShots(items);
        const first = items[0] ?? null;
        setSelectedShotId(first?.id ?? "");
        const initialDraft = first
          ? draftFromShot(first)
          : { ...emptyShot, shot_number: 1 };
        setDraft(initialDraft);
        setBaselineDraft(initialDraft);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Unable to load shots.");
        }
      })
      .finally(() => {
        if (!cancelled) setShotsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedSceneId]);

  useEffect(() => {
    if (!project?.id) {
      setProjectAssets([]);
      return;
    }

    let cancelled = false;
    fetchProjectAssets(project.id)
      .then((rows) => {
        if (!cancelled) setProjectAssets(rows);
      })
      .catch(() => {
        if (!cancelled) setProjectAssets([]);
      });

    return () => {
      cancelled = true;
    };
  }, [project?.id, assetsReloadToken]);

  useEffect(() => {
    setShotLayers([]);
    setSelectedLayerId(null);
    setLayersError(null);

    if (!selectedShotId) {
      setLayersLoading(false);
      return;
    }

    let cancelled = false;
    setLayersLoading(true);

    fetchShotLayers(selectedShotId)
      .then((items) => {
        if (cancelled) return;
        setShotLayers(items);
        const top = [...items].sort((a, b) => b.z_order - a.z_order)[0];
        setSelectedLayerId(top?.id ?? null);
      })
      .catch((err) => {
        if (cancelled) return;
        setShotLayers([]);
        setLayersError(
          err instanceof ApiHttpError
            ? `${err.status}: ${err.message}`
            : err instanceof Error
              ? err.message
              : "Unable to load shot layers.",
        );
      })
      .finally(() => {
        if (!cancelled) setLayersLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedShotId, layersReloadToken]);

  async function handleAddLayer(input: CreateShotLayerInput): Promise<ShotLayer | void> {
    if (!selectedShotId) return;
    setLayersError(null);
    try {
      const created = await addShotLayer(selectedShotId, input);
      setShotLayers((prev) => [...prev, created]);
      setSelectedLayerId(created.id);
      return created;
    } catch (err) {
      setLayersError(
        err instanceof ApiHttpError
          ? `${err.status}: ${err.message}`
          : err instanceof Error
            ? err.message
            : "Failed to add layer.",
      );
    }
  }

  async function handleUpdateLayer(
    layerId: string,
    patch: PatchShotLayerInput,
  ): Promise<ShotLayer | void> {
    setLayersError(null);
    try {
      const updated = await updateShotLayer(layerId, patch);
      setShotLayers((prev) => prev.map((l) => (l.id === layerId ? updated : l)));
      return updated;
    } catch (err) {
      setLayersError(
        err instanceof ApiHttpError
          ? `${err.status}: ${err.message}`
          : err instanceof Error
            ? err.message
            : "Failed to update layer.",
      );
    }
  }

  async function handleRemoveLayer(layerId: string): Promise<void> {
    setLayersError(null);
    try {
      await removeShotLayer(layerId);
      setShotLayers((prev) => {
        const remaining = prev.filter((l) => l.id !== layerId);
        setSelectedLayerId((curr) => {
          if (curr !== layerId) return curr;
          const top = [...remaining].sort((a, b) => b.z_order - a.z_order)[0];
          return top?.id ?? null;
        });
        return remaining;
      });
    } catch (err) {
      setLayersError(
        err instanceof ApiHttpError
          ? `${err.status}: ${err.message}`
          : err instanceof Error
            ? err.message
            : "Failed to remove layer.",
      );
    }
  }

  const selectedEpisode = useMemo(
    () => episodes.find((ep) => ep.id === selectedEpisodeId) ?? null,
    [episodes, selectedEpisodeId],
  );

  const selectedChapter = useMemo(
    () => chapters.find((ch) => ch.id === selectedChapterId) ?? null,
    [chapters, selectedChapterId],
  );

  const selectedScene = useMemo(
    () => scenes.find((sc) => sc.id === selectedSceneId) ?? null,
    [scenes, selectedSceneId],
  );

  const selectedShot = useMemo(
    () => shots.find((sh) => sh.id === selectedShotId) ?? null,
    [shots, selectedShotId],
  );

  const isDirty = useMemo(
    () => JSON.stringify(draft) !== JSON.stringify(baselineDraft),
    [draft, baselineDraft],
  );

  const allExpanded = useMemo(
    () => Object.values(openSections).every(Boolean),
    [openSections],
  );

  function selectShot(shot: Shot) {
    const next = draftFromShot(shot);
    if (shot.id !== selectedShotId) {
      setShotLayers([]);
      setSelectedLayerId(null);
      setLayersError(null);
    }
    setSelectedShotId(shot.id);
    setDraft(next);
    setBaselineDraft(next);
    setNotice("");
    setError("");
  }

  function startNewShot() {
    const nextNumber =
      shots.reduce((highest, shot) => Math.max(highest, shot.shot_number), 0) + 1;
    const next = { ...emptyShot, shot_number: nextNumber };
    setSelectedShotId("");
    setShotLayers([]);
    setSelectedLayerId(null);
    setLayersError(null);
    setDraft(next);
    setBaselineDraft(next);
    setNotice("");
    setError("");
  }

  const handleAssetMutated = useCallback(() => {
    setAssetsReloadToken((n) => n + 1);
  }, []);

  const handleAssignAssetToShot = useCallback((asset: AssetRecord) => {
    setSelectedAsset(asset);
    setPreferredAssetId(asset.id);
    setPreferredRequestKey((k) => k + 1);
    setBottomTab("layers");
  }, []);

  async function handleSave() {
    if (!selectedSceneId) {
      setError("Select a scene before saving a shot.");
      return;
    }

    setSaving(true);
    setNotice("");
    setError("");

    try {
      if (selectedShotId) {
        const updated = await updateShot(selectedSceneId, selectedShotId, draft);
        const next = draftFromShot(updated);
        setShots((current) =>
          current.map((shot) => (shot.id === updated.id ? updated : shot)),
        );
        setDraft(next);
        setBaselineDraft(next);
        setNotice("Shot saved.");
      } else {
        const created = await createShot(selectedSceneId, draft);
        const next = draftFromShot(created);
        setShots((current) =>
          [...current, created].sort((a, b) => a.shot_number - b.shot_number),
        );
        setSelectedShotId(created.id);
        setDraft(next);
        setBaselineDraft(next);
        setNotice("Shot created.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save shot.");
    } finally {
      setSaving(false);
    }
  }

  function updateField<K extends keyof ShotDraft>(field: K, value: ShotDraft[K]) {
    setNotice("");
    setDraft((current) => ({ ...current, [field]: value }));
  }

  function toggleSection(key: InspectorSectionKey) {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  function toggleAllSections() {
    const nextVal = !allExpanded;
    setOpenSections({
      shot: nextVal,
      camera: nextVal,
      performance: nextVal,
      visual: nextVal,
      audio: nextVal,
      render: nextVal,
    });
  }

  if (loading) {
    return (
      <section className="shot-studio-page">
        <div className="shot-studio-empty">Loading Shot Studio...</div>
      </section>
    );
  }

  const projectId = project?.id ?? "";
  const shotCode = `SH ${String(draft.shot_number || 1).padStart(2, "0")}`;

  return (
    <section className="shot-studio-page">
      <header className="shot-workbench-header">
        <div className="shot-header-identity">
          <div className="shot-header-title-row">
            <span className="shot-studio-eyebrow">SHOT STUDIO</span>
            <h1>{project?.name ?? "Production Project"}</h1>
          </div>

          <div className="shot-header-breadcrumbs">
            <span>
              {selectedEpisode
                ? `E${String(selectedEpisode.episode_number).padStart(2, "0")} ${selectedEpisode.title}`
                : "No Episode"}
            </span>
            <span className="shot-crumb-sep">/</span>
            <span>
              {selectedChapter
                ? `C${String(selectedChapter.chapter_number).padStart(2, "0")} ${selectedChapter.title}`
                : "No Chapter"}
            </span>
            <span className="shot-crumb-sep">/</span>
            <span>
              {selectedScene
                ? `S${String(selectedScene.scene_number).padStart(2, "0")} ${selectedScene.title}`
                : "No Scene"}
            </span>
          </div>
        </div>

        <div className="shot-header-controls">
          <div className="shot-active-pill">
            <span className="shot-active-code">{shotCode}</span>
            <strong title={draft.title || "Untitled shot"}>
              {draft.title.trim() || (selectedShotId ? "Untitled shot" : "New shot")}
            </strong>
            <span className={`shot-status-badge is-${draft.status}`}>
              {(pipelineBundle?.pipeline_stage ?? selectedShot?.pipeline_stage ?? draft.status) as PipelineStage}
            </span>
            {isDirty && <span className="shot-dirty-pill">Unsaved</span>}
          </div>

          <div className="shot-header-actions">
            <button
              className="shot-secondary-button"
              type="button"
              onClick={startNewShot}
              disabled={!selectedSceneId}
            >
              + New Shot
            </button>
            <button
              className="shot-primary-button"
              type="button"
              onClick={handleSave}
              disabled={saving || !selectedSceneId}
            >
              {saving ? "Saving..." : selectedShotId ? "Save Shot" : "Create Shot"}
            </button>
          </div>
        </div>
      </header>

      {(notice || error) && (
        <div className={`shot-studio-notice${error ? " is-error" : ""}`}>
          {error || notice}
        </div>
      )}

      <div className="shot-workbench-main">
        <aside className="shot-studio-panel shot-navigator-panel" aria-label="Production Navigator">
          <div className="shot-panel-header">
            <div>
              <span className="shot-panel-kicker">PRODUCTION</span>
              <h2>Navigator</h2>
            </div>
            <button
              className="shot-secondary-button shot-small-button"
              type="button"
              onClick={startNewShot}
              disabled={!selectedSceneId}
            >
              + Shot
            </button>
          </div>

          <div className="shot-nav-tree">
            {episodes.length === 0 ? (
              <div className="shot-list-empty">
                No episodes found. Structure episodes and scenes in Episode Studio first.
              </div>
            ) : (
              episodes.map((episode) => {
                const isEpSelected = episode.id === selectedEpisodeId;
                return (
                  <div className="shot-tree-group" key={episode.id}>
                    <button
                      type="button"
                      className={`shot-tree-node is-episode${isEpSelected ? " is-selected" : ""}`}
                      onClick={() => setSelectedEpisodeId(episode.id)}
                    >
                      <span className="shot-tree-caret">{isEpSelected ? "v" : ">"}</span>
                      <span className="shot-tree-code">
                        E{String(episode.episode_number).padStart(2, "0")}
                      </span>
                      <span className="shot-tree-label">{episode.title}</span>
                    </button>

                    {isEpSelected && (
                      <div className="shot-tree-children">
                        {chapters.length === 0 ? (
                          <div className="shot-tree-empty">No chapters</div>
                        ) : (
                          chapters.map((chapter) => {
                            const isChSelected = chapter.id === selectedChapterId;
                            return (
                              <div className="shot-tree-group" key={chapter.id}>
                                <button
                                  type="button"
                                  className={`shot-tree-node is-chapter${isChSelected ? " is-selected" : ""}`}
                                  onClick={() => setSelectedChapterId(chapter.id)}
                                >
                                  <span className="shot-tree-caret">
                                    {isChSelected ? "v" : ">"}
                                  </span>
                                  <span className="shot-tree-code">
                                    C{String(chapter.chapter_number).padStart(2, "0")}
                                  </span>
                                  <span className="shot-tree-label">{chapter.title}</span>
                                </button>

                                {isChSelected && (
                                  <div className="shot-tree-children">
                                    {scenes.length === 0 ? (
                                      <div className="shot-tree-empty">No scenes</div>
                                    ) : (
                                      scenes.map((scene) => {
                                        const isScSelected = scene.id === selectedSceneId;
                                        return (
                                          <div className="shot-tree-group" key={scene.id}>
                                            <button
                                              type="button"
                                              className={`shot-tree-node is-scene${isScSelected ? " is-selected" : ""}`}
                                              onClick={() => setSelectedSceneId(scene.id)}
                                            >
                                              <span className="shot-tree-caret">
                                                {isScSelected ? "v" : ">"}
                                              </span>
                                              <span className="shot-tree-code">
                                                S{String(scene.scene_number).padStart(2, "0")}
                                              </span>
                                              <span className="shot-tree-label">{scene.title}</span>
                                            </button>

                                            {isScSelected && (
                                              <div className="shot-tree-shots">
                                                {shotsLoading ? (
                                                  <div className="shot-tree-empty">
                                                    Loading shots...
                                                  </div>
                                                ) : shots.length === 0 ? (
                                                  <div className="shot-tree-empty">
                                                    No shots in scene
                                                  </div>
                                                ) : (
                                                  shots.map((shot) => (
                                                    <button
                                                      key={shot.id}
                                                      type="button"
                                                      className={`shot-tree-shot${selectedShotId === shot.id ? " is-active" : ""}`}
                                                      onClick={() => selectShot(shot)}
                                                    >
                                                      <div className="shot-tree-shot-top">
                                                        <span className="shot-number">
                                                          SH {String(shot.shot_number).padStart(3, "0")}
                                                        </span>
                                                        <span className={`shot-dot is-${shot.status}`} />
                                                      </div>
                                                      <strong>
                                                        {shot.title || "Untitled shot"}
                                                      </strong>
                                                      <small>
                                                        {shot.duration.toFixed(1)}s &middot; {shot.status}
                                                      </small>
                                                    </button>
                                                  ))
                                                )}
                                              </div>
                                            )}
                                          </div>
                                        );
                                      })
                                    )}
                                  </div>
                                )}
                              </div>
                            );
                          })
                        )}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {selectedScene && (
            <div className="shot-context-summary">
              <span>SCENE INTENT</span>
              <strong>{selectedScene.location || "No location set"}</strong>
              <p>{selectedScene.actions || "Scene action will appear here."}</p>
            </div>
          )}
        </aside>

        <section className="shot-studio-panel shot-stage-panel" aria-label="Composition Stage">
          <CompositionStage25D
            projectId={projectId}
            scene={selectedScene}
            shot={selectedShot}
            draft={draft}
            layers={shotLayers}
            assets={projectAssets}
            loading={shotsLoading || layersLoading}
            error={layersError}
            selectedLayerId={selectedLayerId}
            onSelectLayer={setSelectedLayerId}
            onUpdateLayer={handleUpdateLayer}
            onRetryLayers={() => setLayersReloadToken((n) => n + 1)}
            onOpenLayersTab={() => setBottomTab("layers")}
            onOpenAssetsTab={() => setBottomTab("assets")}
            motionPreset={motionPreset}
            playheadSec={playheadSec}
            durationSec={previewDurationSec}
            fps={previewFps}
            isPlaying={isPlaying}
            onTogglePlay={() => setIsPlaying((p) => !p)}
            onSeekPlayhead={(t) => {
              setIsPlaying(false);
              setPlayheadSec(t);
            }}
          />
        </section>

        <aside className="shot-studio-panel shot-inspector-panel" aria-label="Shot Inspector">
          <div className="shot-panel-header">
            <div>
              <span className="shot-panel-kicker">SHOT INSPECTOR</span>
              <h2>{selectedShotId ? shotCode : `New ${shotCode}`}</h2>
            </div>
            <button
              type="button"
              className="shot-ghost-button"
              onClick={toggleAllSections}
            >
              {allExpanded ? "Collapse all" : "Expand all"}
            </button>
          </div>

          <div className="shot-inspector-body">
            <InspectorGroup
              kicker="SHOT"
              title="Identity"
              open={openSections.shot}
              onToggle={() => toggleSection("shot")}
            >
              <div className="shot-inspector-grid-2">
                <Field
                  label="Shot #"
                  value={draft.shot_number}
                  type="number"
                  onChange={(value) => updateField("shot_number", Number(value))}
                />
                <Field
                  label="Duration (s)"
                  value={draft.duration}
                  type="number"
                  step="0.1"
                  onChange={(value) => updateField("duration", Number(value))}
                />
              </div>
              <TextField
                label="Title"
                value={draft.title}
                onChange={(value) => updateField("title", value)}
              />
              <label className="shot-field">
                <span>Status</span>
                <select
                  value={draft.status}
                  onChange={(event) =>
                    updateField("status", event.target.value as ShotDraft["status"])
                  }
                >
                  <option value="draft">Draft</option>
                  <option value="approved">Approved</option>
                </select>
              </label>
            </InspectorGroup>

            <InspectorGroup
              kicker="CAMERA"
              title="Camera & Composition"
              open={openSections.camera}
              onToggle={() => toggleSection("camera")}
            >
              <TextField
                label="Camera"
                value={draft.camera}
                onChange={(value) => updateField("camera", value)}
              />
              <TextField
                label="Composition"
                value={draft.composition}
                onChange={(value) => updateField("composition", value)}
              />
            </InspectorGroup>

            <InspectorGroup
              kicker="PERFORMANCE"
              title="Characters & Dialogue"
              open={openSections.performance}
              onToggle={() => toggleSection("performance")}
            >
              <TextArea
                label="Characters"
                value={draft.characters}
                onChange={(value) => updateField("characters", value)}
              />
              <TextArea
                label="Poses"
                value={draft.poses}
                onChange={(value) => updateField("poses", value)}
              />
              <TextField
                label="Emotion"
                value={draft.emotion}
                onChange={(value) => updateField("emotion", value)}
              />
              <TextArea
                label="Dialogue"
                value={draft.dialogue}
                onChange={(value) => updateField("dialogue", value)}
              />
            </InspectorGroup>

            <InspectorGroup
              kicker="VISUAL"
              title="Lighting, Motion & Planes"
              open={openSections.visual}
              onToggle={() => toggleSection("visual")}
            >
              <TextField
                label="Lighting"
                value={draft.lighting}
                onChange={(value) => updateField("lighting", value)}
              />
              <TextArea
                label="Effects"
                value={draft.effects}
                onChange={(value) => updateField("effects", value)}
              />
              <TextArea
                label="Motion"
                value={draft.motion}
                onChange={(value) => updateField("motion", value)}
              />
              <TextField
                label="Transition"
                value={draft.transition}
                onChange={(value) => updateField("transition", value)}
              />
              <div className="shot-inspector-subhead">2.5D Depth Cues</div>
              <TextArea
                label="Background"
                value={draft.background}
                onChange={(value) => updateField("background", value)}
              />
              <TextArea
                label="Midground"
                value={draft.midground}
                onChange={(value) => updateField("midground", value)}
              />
              <TextArea
                label="Foreground"
                value={draft.foreground}
                onChange={(value) => updateField("foreground", value)}
              />
            </InspectorGroup>

            <InspectorGroup
              kicker="AUDIO"
              title="Music & SFX"
              open={openSections.audio}
              onToggle={() => toggleSection("audio")}
            >
              <TextArea
                label="Music"
                value={draft.music}
                onChange={(value) => updateField("music", value)}
              />
              <TextArea
                label="SFX"
                value={draft.sfx}
                onChange={(value) => updateField("sfx", value)}
              />
            </InspectorGroup>

            <InspectorGroup
              kicker="RENDER"
              title="Render Settings"
              open={openSections.render}
              onToggle={() => toggleSection("render")}
            >
              <TextArea
                label="Render settings"
                value={draft.render_settings}
                onChange={(value) => updateField("render_settings", value)}
              />
            </InspectorGroup>
          </div>
        </aside>
      </div>

      <section className="shot-studio-panel shot-bottom-workspace" aria-label="Production Tray">
        <div className="shot-bottom-tabs">
          <div className="shot-tab-list" role="tablist" aria-label="Workspace panels">
            <button
              type="button"
              role="tab"
              aria-selected={bottomTab === "assets"}
              className={`shot-tab-btn${bottomTab === "assets" ? " is-active" : ""}`}
              onClick={() => setBottomTab("assets")}
            >
              ASSETS
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={bottomTab === "layers"}
              className={`shot-tab-btn${bottomTab === "layers" ? " is-active" : ""}`}
              onClick={() => setBottomTab("layers")}
            >
              LAYERS
              <span className="shot-tab-count">{shotLayers.length}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={bottomTab === "composition"}
              className={`shot-tab-btn${bottomTab === "composition" ? " is-active" : ""}`}
              onClick={() => setBottomTab("composition")}
            >
              COMPOSITION
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={bottomTab === "pipeline"}
              className={`shot-tab-btn${bottomTab === "pipeline" ? " is-active" : ""}`}
              onClick={() => setBottomTab("pipeline")}
            >
              PIPELINE &amp; RENDER
            </button>
          </div>

          <div className="shot-bottom-meta">
            <span>
              {selectedShot
                ? `Active Shot: ${shotCode} (${selectedShot.title || "Untitled"})`
                : "No persisted shot selected"}
            </span>
          </div>
        </div>

        <div className="shot-bottom-content">
          <div className="shot-tab-panel" hidden={bottomTab !== "assets"}>
            <AssetLibraryPanel
              projectId={projectId}
              selectedAssetId={selectedAsset?.id ?? null}
              onSelectAsset={setSelectedAsset}
              onAssetMutated={handleAssetMutated}
              onAssignToShot={handleAssignAssetToShot}
              canAssignToShot={Boolean(selectedShotId)}
            />
          </div>

          <div className="shot-tab-panel" hidden={bottomTab !== "layers"}>
            <ShotLayerStackPanel
              projectId={projectId}
              shotId={selectedShotId || null}
              layers={shotLayers}
              assets={projectAssets}
              loading={layersLoading}
              error={layersError}
              selectedLayerId={selectedLayerId}
              preferredAssetId={preferredAssetId}
              preferredRequestKey={preferredRequestKey}
              onSelectLayer={setSelectedLayerId}
              onAddLayer={handleAddLayer}
              onUpdateLayer={handleUpdateLayer}
              onRemoveLayer={handleRemoveLayer}
              onOpenAssetsTab={() => setBottomTab("assets")}
            />
          </div>

          <div className="shot-tab-panel" hidden={bottomTab !== "composition"}>
            <div className="shot-composition-tray">
              <div className="shot-composition-summary">
                <div>
                  <span className="shot-panel-kicker">2.5D COMPOSITION WORKSPACE</span>
                  <h3>Stage &amp; Layer Binding Overview</h3>
                  <p>
                    Use the Layers tab to assign assets to depth planes (background,
                    midground, character, foreground, overlay). Interactive 2.5D canvas
                    transforms and keyframes will attach directly to the stage slot above.
                  </p>
                </div>
                <div className="shot-composition-actions">
                  <button
                    type="button"
                    className="shot-secondary-button shot-small-button"
                    onClick={() => setBottomTab("layers")}
                  >
                    Manage Layer Stack
                  </button>
                  <button
                    type="button"
                    className="shot-secondary-button shot-small-button"
                    onClick={() => setBottomTab("assets")}
                  >
                    Browse Project Assets
                  </button>
                </div>
              </div>

              <div className="shot-composition-cards">
                <div className="shot-comp-card">
                  <span>BOUND LAYERS</span>
                  <strong>{shotLayers.length}</strong>
                  <small>
                    {shotLayers.filter((l) => l.visible).length} visible in shot
                  </small>
                </div>
                <div className="shot-comp-card">
                  <span>CAMERA INTENT</span>
                  <strong>{draft.camera.trim() || "Not set"}</strong>
                  <small>{draft.composition.trim() || "No framing notes"}</small>
                </div>
                <div className="shot-comp-card">
                  <span>MOTION &amp; PACE</span>
                  <strong>{draft.duration.toFixed(1)}s</strong>
                  <small>{draft.motion.trim() || "Static motion cue"}</small>
                </div>
              </div>
            </div>
          </div>
          <div className="shot-tab-panel" hidden={bottomTab !== "pipeline"}>
            <Milestone65WorkbenchDock
              shotId={selectedShotId}
              layerIds={shotLayers.map((l) => l.id)}
              playheadSec={playheadSec}
              isPlaying={isPlaying}
              onTogglePlay={() => setIsPlaying((p) => !p)}
              onSeekPlayhead={(t) => {
                setIsPlaying(false);
                setPlayheadSec(t);
              }}
              onAnimationConfigChange={handleAnimConfigChange}
              onPipelineUpdated={handlePipelineUpdated}
            />
          </div>
        </div>
      </section>
    </section>
  );
}

function InspectorGroup({
  kicker,
  title,
  open,
  onToggle,
  children,
}: {
  kicker: string;
  title: string;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  return (
    <section className={`shot-inspector-group${open ? " is-open" : ""}`}>
      <button
        type="button"
        className="shot-inspector-group-toggle"
        onClick={onToggle}
        aria-expanded={open}
      >
        <div>
          <span className="shot-inspector-kicker">{kicker}</span>
          <strong>{title}</strong>
        </div>
        <span className="shot-inspector-chevron">{open ? "-" : "+"}</span>
      </button>
      {open && <div className="shot-inspector-fields">{children}</div>}
    </section>
  );
}

function Field({
  label,
  value,
  type = "text",
  step,
  onChange,
}: {
  label: string;
  value: number;
  type?: string;
  step?: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="shot-field">
      <span>{label}</span>
      <input
        type={type}
        step={step}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        min={type === "number" ? 0 : undefined}
      />
    </label>
  );
}

function TextField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="shot-field">
      <span>{label}</span>
      <input value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function TextArea({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="shot-field">
      <span>{label}</span>
      <textarea
        rows={2}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

