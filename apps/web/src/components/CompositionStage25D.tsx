import { useEffect, useMemo, useRef, useState } from "react";
import type { AssetRecord } from "../api/assets";
import type { Scene } from "../api/episodes";
import type { LayerPlane, PatchShotLayerInput, ShotLayer } from "../api/shotLayers";
import type { Shot, ShotDraft } from "../api/shots";
import { evaluateLayerAtTime, type AnimationTrack } from "../m65/milestone65";

export interface CompositionStage25DProps {
  projectId: string;
  scene: Scene | null;
  shot: Shot | null;
  draft: ShotDraft;
  layers: ShotLayer[];
  assets: AssetRecord[];
  loading?: boolean;
  error?: string | null;
  selectedLayerId: string | null;
  onSelectLayer: (layerId: string | null) => void;
  onUpdateLayer?: (layerId: string, patch: PatchShotLayerInput) => Promise<ShotLayer | void> | void;
  onRetryLayers?: () => void;
  onOpenLayersTab?: () => void;
  onOpenAssetsTab?: () => void;
  motionPreset?: AnimationTrack["preset"];
  playheadSec?: number;
  durationSec?: number;
  fps?: number;
  isPlaying?: boolean;
  onTogglePlay?: () => void;
  onSeekPlayhead?: (timeSec: number) => void;
}

const PLANE_DEPTH_FACTOR: Record<LayerPlane, number> = {
  background: 0.15,
  midground: 0.38,
  character: 0.62,
  foreground: 0.9,
  overlay: 0.05,
};

const PLANE_SHORT_LABEL: Record<LayerPlane, string> = {
  background: "BG",
  midground: "MG",
  character: "CHAR",
  foreground: "FG",
  overlay: "OVL",
};

function formatTimecode(seconds: number): string {
  const safe = Number.isFinite(seconds) && seconds > 0 ? seconds : 0;
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${secs.toFixed(1).padStart(4, "0")}`;
}

function resolveAssetPreviewUrl(asset?: AssetRecord | null): string | null {
  if (!asset || asset.technical_status === "missing") return null;
  if (asset.asset_type && asset.asset_type !== "image") return null;
  const path = asset.source_path?.trim() || asset.file_path?.trim();
  if (path && /^(\/|\.\/|https?:\/\/|data:image\/|blob:)/i.test(path)) {
    return path;
  }
  if (asset.id && asset.file_path) {
    return `http://127.0.0.1:8001/api/assets/${encodeURIComponent(asset.id)}/file`;
  }
  return null;
}

export default function CompositionStage25D({
  projectId,
  scene,
  shot,
  draft,
  layers,
  assets,
  loading = false,
  error = null,
  selectedLayerId,
  onSelectLayer,
  onUpdateLayer,
  onRetryLayers,
  onOpenLayersTab,
  onOpenAssetsTab,
  motionPreset = "none",
  playheadSec = 0,
  durationSec,
  fps = 24,
  isPlaying = false,
  onTogglePlay,
  onSeekPlayhead,
}: CompositionStage25DProps) {
  const [showGuides, setShowGuides] = useState(true);
  const [parallaxEnabled, setParallaxEnabled] = useState(true);
  const [viewportWidth, setViewportWidth] = useState(680);
  const [pointerOffset, setPointerOffset] = useState({ x: 0, y: 0 });
  const [failedImageIds, setFailedImageIds] = useState<Record<string, boolean>>({});
  const [dragPreview, setDragPreview] = useState<{
    layerId: string;
    x: number;
    y: number;
  } | null>(null);

  const viewportRef = useRef<HTMLDivElement | null>(null);
  const dragSessionRef = useRef<{
    layerId: string;
    startClientX: number;
    startClientY: number;
    originX: number;
    originY: number;
    moved: boolean;
  } | null>(null);

  useEffect(() => {
    const node = viewportRef.current;
    if (!node) return;
    setViewportWidth(node.clientWidth || 680);

    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      const nextWidth = entries[0]?.contentRect.width;
      if (nextWidth && nextWidth > 0) {
        setViewportWidth(nextWidth);
      }
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    dragSessionRef.current = null;
    setDragPreview(null);
    setFailedImageIds({});
    setPointerOffset({ x: 0, y: 0 });
  }, [shot?.id]);

  const stageScale = viewportWidth / 1280;

  const assetMap = useMemo(() => {
    const map = new Map<string, AssetRecord>();
    for (const a of assets) map.set(a.id, a);
    return map;
  }, [assets]);

  const sortedVisibleLayers = useMemo(
    () =>
      layers
        .filter((layer) => layer.visible !== false)
        .sort((a, b) => a.z_order - b.z_order),
    [layers]
  );

  const selectedLayer = useMemo(
    () => layers.find((layer) => layer.id === selectedLayerId) ?? null,
    [layers, selectedLayerId]
  );

  const shotCode = `SH ${String(draft.shot_number || 1).padStart(2, "0")}`;
  const activeDuration = durationSec && durationSec > 0 ? durationSec : (draft.duration > 0 ? draft.duration : 5);
  const durationLabel = formatTimecode(activeDuration);
  const playheadPct = activeDuration > 0 ? Math.max(0, Math.min(100, (playheadSec / activeDuration) * 100)) : 0;

  const handleViewportPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const drag = dragSessionRef.current;
    if (drag) {
      const dxClient = e.clientX - drag.startClientX;
      const dyClient = e.clientY - drag.startClientY;
      if (!drag.moved && Math.hypot(dxClient, dyClient) > 4) {
        drag.moved = true;
      }
      if (drag.moved) {
        const safeScale = stageScale > 0 ? stageScale : 1;
        setDragPreview({
          layerId: drag.layerId,
          x: Math.round(drag.originX + dxClient / safeScale),
          y: Math.round(drag.originY + dyClient / safeScale),
        });
      }
      return;
    }

    if (!parallaxEnabled || !viewportRef.current) return;
    const rect = viewportRef.current.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    const ny = ((e.clientY - rect.top) / rect.height) * 2 - 1;
    setPointerOffset({
      x: Math.max(-1, Math.min(1, nx)),
      y: Math.max(-1, Math.min(1, ny)),
    });
  };

  const handleViewportPointerUp = () => {
    const drag = dragSessionRef.current;
    if (!drag) return;
    dragSessionRef.current = null;

    if (drag.moved && dragPreview && dragPreview.layerId === drag.layerId) {
      const committedX = dragPreview.x;
      const committedY = dragPreview.y;
      setDragPreview(null);
      if (onUpdateLayer && (committedX !== drag.originX || committedY !== drag.originY)) {
        void onUpdateLayer(drag.layerId, { x: committedX, y: committedY });
      }
    } else {
      setDragPreview(null);
    }
  };

  const handleViewportPointerLeave = () => {
    handleViewportPointerUp();
    setPointerOffset({ x: 0, y: 0 });
  };

  return (
    <div className="stage25d-shell" data-stage-slot="CompositionStage25D">
      <div className="stage25d-toolbar">
        <div className="stage25d-toolbar-left">
          <span className="stage25d-pill">2.5D STAGE</span>
          <span className="stage25d-shot-label">
            {shotCode} &middot; {draft.title.trim() || "Untitled Shot"}
          </span>
          {scene && (
            <span className="stage25d-scene-tag">
              S{String(scene.scene_number).padStart(2, "0")} &middot; {scene.location || scene.title}
            </span>
          )}
        </div>

        <div className="stage25d-toolbar-right">
          <button
            type="button"
            className={`stage25d-toggle${showGuides ? " is-active" : ""}`}
            onClick={() => setShowGuides((v) => !v)}
          >
            Guides
          </button>
          <button
            type="button"
            className={`stage25d-toggle${parallaxEnabled ? " is-active" : ""}`}
            onClick={() => {
              setParallaxEnabled((v) => !v);
              setPointerOffset({ x: 0, y: 0 });
            }}
          >
            Parallax
          </button>
          <span className="stage25d-spec">16:9 &middot; 1280x720</span>
        </div>
      </div>

      <div className="stage25d-canvas-mat">
        <div
          ref={viewportRef}
          className="stage25d-viewport"
          data-stage-component="CompositionStage25D"
          data-project-id={projectId}
          data-shot-id={shot?.id ?? "unsaved"}
          onPointerMove={handleViewportPointerMove}
          onPointerUp={handleViewportPointerUp}
          onPointerLeave={handleViewportPointerLeave}
        >
          <div className="stage25d-layers-canvas">
            {sortedVisibleLayers.map((layer, index) => {
              const asset = assetMap.get(layer.asset_id) ?? null;
              const displayName =
                layer.asset_name ?? asset?.name ?? layer.asset_id.slice(0, 8);
              const previewUrl = failedImageIds[layer.id]
                ? null
                : resolveAssetPreviewUrl(asset);
              const isSelected = layer.id === selectedLayerId;

              const activeX =
                dragPreview?.layerId === layer.id ? dragPreview.x : layer.x;
              const activeY =
                dragPreview?.layerId === layer.id ? dragPreview.y : layer.y;

              const depthFactor =
                layer.parallax !== 0
                  ? layer.parallax
                  : PLANE_DEPTH_FACTOR[layer.layer_plane];
              const parallaxDx = parallaxEnabled
                ? pointerOffset.x * depthFactor * 26 * stageScale
                : 0;
              const parallaxDy = parallaxEnabled
                ? pointerOffset.y * depthFactor * 16 * stageScale
                : 0;

              const motionEval = evaluateLayerAtTime(
                { id: layer.id, layerId: layer.id, label: displayName, preset: motionPreset, keyframes: [] },
                playheadSec,
                activeDuration
              );
              const motionWeight = 0.5 + depthFactor * 0.5;
              const tx = (activeX + motionEval.x * motionWeight) * stageScale + parallaxDx;
              const ty = (activeY + motionEval.y * motionWeight) * stageScale + parallaxDy;
              const effScale = layer.scale * motionEval.scale;
              const effRotation = layer.rotation + motionEval.rotation;
              const effOpacity = Math.max(0, Math.min(1, layer.opacity * motionEval.opacity));

              return (
                <div
                  key={layer.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`Layer ${displayName}, plane ${layer.layer_plane}, z-order ${layer.z_order}`}
                  className={`stage25d-layer is-plane-${layer.layer_plane}${isSelected ? " is-selected" : ""}${dragPreview?.layerId === layer.id ? " is-dragging" : ""}`}
                  style={{
                    zIndex: 100 + index,
                    opacity: effOpacity,
                    transform: `translate3d(calc(-50% + ${tx.toFixed(2)}px), calc(-50% + ${ty.toFixed(2)}px), 0) rotate(${effRotation.toFixed(2)}deg) scale(${effScale.toFixed(3)})`,
                  }}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSelectLayer(layer.id);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelectLayer(layer.id);
                    }
                  }}
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    onSelectLayer(layer.id);
                    if (!onUpdateLayer) return;
                    dragSessionRef.current = {
                      layerId: layer.id,
                      startClientX: e.clientX,
                      startClientY: e.clientY,
                      originX: layer.x,
                      originY: layer.y,
                      moved: false,
                    };
                  }}
                >
                  {previewUrl ? (
                    <div className="stage25d-layer-media">
                      <img
                        src={previewUrl}
                        alt={displayName}
                        draggable={false}
                        onError={() =>
                          setFailedImageIds((prev) => ({
                            ...prev,
                            [layer.id]: true,
                          }))
                        }
                      />
                    </div>
                  ) : (
                    <div className="stage25d-layer-card">
                      <div className="stage25d-layer-card-head">
                        <span className="stage25d-plane-tag">
                          {PLANE_SHORT_LABEL[layer.layer_plane]}
                        </span>
                        <span className="stage25d-layer-z">z:{layer.z_order}</span>
                      </div>
                      <strong className="stage25d-layer-name">{displayName}</strong>
                      <div className="stage25d-layer-meta">
                        <span>{asset?.asset_type ?? layer.layer_plane}</span>
                        {asset?.width && asset?.height ? (
                          <span>
                            {asset.width}x{asset.height}
                          </span>
                        ) : null}
                        {asset?.technical_status === "missing" && (
                          <span className="stage25d-layer-warn">missing source</span>
                        )}
                      </div>
                    </div>
                  )}

                  {isSelected && (
                    <div className="stage25d-selection-badge">
                      {displayName} &middot; z:{layer.z_order}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {showGuides && (
            <div className="stage25d-guides" aria-hidden="true">
              <div className="stage25d-safe-action" />
              <div className="stage25d-safe-title" />
              <span className="stage25d-grid-v1" />
              <span className="stage25d-grid-v2" />
              <span className="stage25d-grid-h1" />
              <span className="stage25d-grid-h2" />
              <span className="stage25d-crosshair" />
            </div>
          )}

          <div className="stage25d-hud-top">
            <div className="stage25d-hud-chip">
              <span>CAMERA</span>
              <strong>{draft.camera.trim() || "Unassigned"}</strong>
            </div>
            <div className="stage25d-hud-chip">
              <span>LIGHTING</span>
              <strong>{draft.lighting.trim() || "Default key"}</strong>
            </div>
            <div className="stage25d-hud-chip">
              <span>LAYERS</span>
              <strong>
                {sortedVisibleLayers.length}/{layers.length} visible
              </strong>
            </div>
          </div>

          {loading ? (
            <div className="stage25d-empty-state" role="status">
              <span className="stage25d-slot-kicker">2.5D COMPOSITION</span>
              <h3>Loading shot composition...</h3>
              <p>Fetching depth layers and asset bindings for {shotCode}.</p>
            </div>
          ) : error ? (
            <div className="stage25d-empty-state is-error" role="alert">
              <span className="stage25d-slot-kicker">STAGE LOAD ERROR</span>
              <h3>Unable to load shot layers</h3>
              <p>{error}</p>
              {onRetryLayers && (
                <div className="stage25d-slot-actions">
                  <button type="button" className="stage25d-action-btn" onClick={onRetryLayers}>
                    Retry
                  </button>
                </div>
              )}
            </div>
          ) : !shot ? (
            <div className="stage25d-empty-state">
              <span className="stage25d-slot-kicker">UNSAVED SHOT DRAFT</span>
              <h3>Create this shot to compose layers</h3>
              <p>Save the shot in the header first, then bind assets and 2.5D depth planes.</p>
            </div>
          ) : layers.length === 0 ? (
            <div className="stage25d-empty-state">
              <span className="stage25d-slot-kicker">2.5D COMPOSITION</span>
              <h3>No layers in this shot</h3>
              <p>Add an asset or layer to begin composing the shot.</p>
              <div className="stage25d-slot-actions">
                {onOpenLayersTab && (
                  <button type="button" className="stage25d-action-btn" onClick={onOpenLayersTab}>
                    Open Layer Stack
                  </button>
                )}
                {onOpenAssetsTab && (
                  <button type="button" className="stage25d-action-btn" onClick={onOpenAssetsTab}>
                    Open Asset Bin
                  </button>
                )}
              </div>
            </div>
          ) : sortedVisibleLayers.length === 0 ? (
            <div className="stage25d-empty-state">
              <span className="stage25d-slot-kicker">ALL LAYERS HIDDEN</span>
              <h3>{layers.length} hidden layer{layers.length === 1 ? "" : "s"}</h3>
              <p>Toggle layer visibility in the Shot Layer Stack to preview them on stage.</p>
              {onOpenLayersTab && (
                <div className="stage25d-slot-actions">
                  <button type="button" className="stage25d-action-btn" onClick={onOpenLayersTab}>
                    Show Layers
                  </button>
                </div>
              )}
            </div>
          ) : null}

          <div className="stage25d-hud-bottom">
            <span>
              {selectedLayer
                ? `SELECTED: ${selectedLayer.asset_name ?? assetMap.get(selectedLayer.asset_id)?.name ?? selectedLayer.asset_id.slice(0, 8)} | x:${Math.round(dragPreview?.layerId === selectedLayer.id ? dragPreview.x : selectedLayer.x)} y:${Math.round(dragPreview?.layerId === selectedLayer.id ? dragPreview.y : selectedLayer.y)} | sc:${selectedLayer.scale} | rot:${selectedLayer.rotation}deg | op:${selectedLayer.opacity}`
                : `MOTION: ${draft.motion.trim() || "Static"}`}
            </span>
            <span>TRANSITION: {draft.transition.trim() || "Cut"}</span>
          </div>
        </div>
      </div>

      <div className="stage25d-transport">
        <div className="stage25d-transport-controls">
          <button
            type="button"
            className="stage25d-play-btn"
            disabled={!shot || !onTogglePlay}
            onClick={() => onTogglePlay?.()}
            aria-label={isPlaying ? "Pause 2.5D preview" : "Play 2.5D preview"}
            title={isPlaying ? "Pause 2.5D preview" : "Play 2.5D preview"}
          >
            {isPlaying ? "||" : (
              <svg width="10" height="10" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true">
                <path d="M2.5 1.5L10.5 6L2.5 10.5V1.5Z" />
              </svg>
            )}
          </button>
          <span className="stage25d-timecode">{formatTimecode(playheadSec)} / {durationLabel}</span>
        </div>

        <div className="stage25d-scrub-track" style={{ position: "relative" }}>
          <div className="stage25d-scrub-fill" style={{ width: `${playheadPct}%` }} />
          <div className="stage25d-scrub-head" style={{ left: `${playheadPct}%` }} />
          {onSeekPlayhead && (
            <input
              type="range"
              aria-label="Playhead scrub"
              min={0}
              max={activeDuration}
              step={0.1}
              value={Math.min(playheadSec, activeDuration)}
              onChange={(e) => onSeekPlayhead(Number(e.target.value))}
              style={{ position: "absolute", inset: 0, width: "100%", opacity: 0, cursor: "pointer" }}
            />
          )}
        </div>

        <div className="stage25d-transport-meta">
          <span>{fps} FPS</span>
          <span>{motionPreset.toUpperCase()}</span>
          <span>{(shot?.pipeline_stage || draft.status).toUpperCase()}</span>
        </div>
      </div>
    </div>
  );
}
