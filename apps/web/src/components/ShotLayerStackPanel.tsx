import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ApiHttpError, type AssetRecord, fetchProjectAssets } from "../api/assets";
import {
  addShotLayer,
  type CreateShotLayerInput,
  fetchShotLayers,
  type LayerPlane,
  type PatchShotLayerInput,
  removeShotLayer,
  type ShotLayer,
  updateShotLayer,
} from "../api/shotLayers";

interface ShotLayerStackPanelProps {
  projectId: string;
  shotId: string | null;
  layers?: ShotLayer[];
  assets?: AssetRecord[];
  loading?: boolean;
  error?: string | null;
  selectedLayerId?: string | null;
  preferredAssetId?: string | null;
  preferredRequestKey?: number;
  onSelectLayer?: (layerId: string | null) => void;
  onAddLayer?: (input: CreateShotLayerInput) => Promise<ShotLayer | void>;
  onUpdateLayer?: (layerId: string, patch: PatchShotLayerInput) => Promise<ShotLayer | void>;
  onRemoveLayer?: (layerId: string) => Promise<void>;
  onOpenAssetsTab?: () => void;
}

const PLANES: LayerPlane[] = ["foreground", "character", "midground", "background", "overlay"];

function formatError(err: unknown, fallback: string): string {
  if (err instanceof ApiHttpError) return `${err.status}: ${err.message}`;
  if (err instanceof Error) return err.message;
  return fallback;
}

function NumericLayerField({
  label,
  value,
  step = "1",
  onCommit,
}: {
  label: string;
  value: number;
  step?: string;
  onCommit: (nextValue: number) => void;
}) {
  const [text, setText] = useState(String(value));

  useEffect(() => {
    setText(String(value));
  }, [value]);

  const commit = () => {
    const parsed = Number(text);
    if (!Number.isFinite(parsed)) {
      setText(String(value));
      return;
    }
    if (parsed !== value) {
      onCommit(parsed);
    }
  };

  return (
    <label>
      {label}
      <input
        type="number"
        step={step}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.currentTarget.blur();
          }
        }}
      />
    </label>
  );
}

export const ShotLayerStackPanel: React.FC<ShotLayerStackPanelProps> = ({
  projectId,
  shotId,
  layers: controlledLayers,
  assets: controlledAssets,
  loading: controlledLoading,
  error: controlledError,
  selectedLayerId: controlledSelectedLayerId,
  preferredAssetId,
  preferredRequestKey,
  onSelectLayer,
  onAddLayer,
  onUpdateLayer,
  onRemoveLayer,
  onOpenAssetsTab,
}) => {
  const isControlled = controlledLayers !== undefined;

  const [localLayers, setLocalLayers] = useState<ShotLayer[]>([]);
  const [localAssets, setLocalAssets] = useState<AssetRecord[]>([]);
  const [localLoading, setLocalLoading] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [localSelectedLayerId, setLocalSelectedLayerId] = useState<string | null>(null);

  const [pickerOpen, setPickerOpen] = useState(false);
  const [assetId, setAssetId] = useState("");
  const [plane, setPlane] = useState<LayerPlane>("character");
  const [zOrder, setZOrder] = useState(10);
  const [adding, setAdding] = useState(false);

  const layers = controlledLayers ?? localLayers;
  const assets = controlledAssets ?? localAssets;
  const loading = controlledLoading ?? localLoading;
  const error = controlledError !== undefined ? controlledError : localError;
  const selectedLayerId =
    controlledSelectedLayerId !== undefined ? controlledSelectedLayerId : localSelectedLayerId;

  const selectLayer = useCallback(
    (id: string | null) => {
      if (onSelectLayer) {
        onSelectLayer(id);
      } else {
        setLocalSelectedLayerId(id);
      }
    },
    [onSelectLayer]
  );

  const loadData = useCallback(async () => {
    if (isControlled) return;
    if (!shotId) {
      setLocalLayers([]);
      return;
    }
    setLocalLoading(true);
    setLocalError(null);
    try {
      const [layerRows, assetRows] = await Promise.all([
        fetchShotLayers(shotId),
        projectId ? fetchProjectAssets(projectId) : Promise.resolve([]),
      ]);
      setLocalLayers(layerRows);
      setLocalAssets(assetRows);
    } catch (err: unknown) {
      setLocalError(formatError(err, "Unable to load shot layers."));
    } finally {
      setLocalLoading(false);
    }
  }, [isControlled, shotId, projectId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    setPickerOpen(false);
  }, [shotId]);

  useEffect(() => {
    if (!preferredAssetId || !preferredRequestKey) return;
    const match = assets.find((a) => a.id === preferredAssetId);
    if (!match) return;
    setAssetId(match.id);
    if (match.purpose && PLANES.includes(match.purpose as LayerPlane)) {
      setPlane(match.purpose as LayerPlane);
    }
    const maxZ = layers.reduce((m, l) => Math.max(m, l.z_order), 0);
    setZOrder(layers.length > 0 ? maxZ + 10 : 10);
    setPickerOpen(true);
  }, [preferredAssetId, preferredRequestKey, assets, layers]);

  useEffect(() => {
    if (assets.length > 0 && (!assetId || !assets.some((a) => a.id === assetId))) {
      setAssetId(assets[0].id);
    }
  }, [assets, assetId]);

  const orderedLayers = useMemo(
    () => [...layers].sort((a, b) => b.z_order - a.z_order),
    [layers]
  );

  const activeLayer = useMemo(
    () => orderedLayers.find((l) => l.id === selectedLayerId) ?? orderedLayers[0] ?? null,
    [orderedLayers, selectedLayerId]
  );

  const assetNameMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const a of assets) map.set(a.id, a.name);
    return map;
  }, [assets]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shotId || !assetId) return;
    setAdding(true);
    if (!isControlled) setLocalError(null);
    try {
      const payload: CreateShotLayerInput = {
        asset_id: assetId,
        layer_plane: plane,
        z_order: Number(zOrder),
        x: 0,
        y: 0,
        opacity: 1,
        scale: 1,
        rotation: 0,
        parallax: 0,
        visible: true,
      };
      if (onAddLayer) {
        const created = await onAddLayer(payload);
        setPickerOpen(false);
        if (created) selectLayer(created.id);
      } else {
        const created = await addShotLayer(shotId, payload);
        setPickerOpen(false);
        await loadData();
        selectLayer(created.id);
      }
    } catch (err: unknown) {
      if (!isControlled) setLocalError(formatError(err, "Failed to add layer."));
    } finally {
      setAdding(false);
    }
  };

  const handlePatchLayer = async (layerId: string, patch: PatchShotLayerInput) => {
    if (!isControlled) setLocalError(null);
    try {
      if (onUpdateLayer) {
        await onUpdateLayer(layerId, patch);
      } else {
        const updated = await updateShotLayer(layerId, patch);
        setLocalLayers((prev) => prev.map((l) => (l.id === layerId ? updated : l)));
      }
    } catch (err: unknown) {
      if (!isControlled) setLocalError(formatError(err, "Failed to update layer."));
    }
  };

  const handleDelete = async (layer: ShotLayer) => {
    if (!window.confirm(`Remove layer "${layer.asset_name ?? layer.asset_id}" from this shot?`)) return;
    if (!isControlled) setLocalError(null);
    try {
      if (onRemoveLayer) {
        await onRemoveLayer(layer.id);
      } else {
        await removeShotLayer(layer.id);
        await loadData();
      }
    } catch (err: unknown) {
      if (!isControlled) setLocalError(formatError(err, "Failed to remove layer."));
    }
  };

  if (!shotId) {
    return (
      <section className="rraw-layer-stack">
        <h3>Shot Layer Stack</h3>
        <p className="rraw-muted">Select a shot to manage its 2.5D layer stack.</p>
      </section>
    );
  }

  return (
    <section className="rraw-layer-stack" aria-label="Shot Layer Stack">
      <div className="rraw-panel-header">
        <div>
          <h3>Shot Layer Stack</h3>
          <p className="rraw-muted">Ordered by z_order; live-synced with 2.5D Stage.</p>
        </div>
        <button
          type="button"
          onClick={() => {
            if (!pickerOpen) {
              const maxZ = layers.reduce((m, l) => Math.max(m, l.z_order), 0);
              setZOrder(layers.length > 0 ? maxZ + 10 : 10);
            }
            setPickerOpen((o) => !o);
          }}
        >
          {pickerOpen ? "Close Picker" : "Add Asset"}
        </button>
      </div>

      {error && <div className="rraw-error-banner">{error}</div>}

      {pickerOpen && (
        assets.length === 0 ? (
          <div className="rraw-warn-banner rraw-picker-empty">
            <span>No assets in this project yet. Import an asset first to assign it to this shot.</span>
            {onOpenAssetsTab && (
              <button type="button" onClick={onOpenAssetsTab}>
                Open Assets
              </button>
            )}
          </div>
        ) : (
          <form className="rraw-layer-picker" onSubmit={(e) => void handleAdd(e)}>
            <select value={assetId} onChange={(e) => setAssetId(e.target.value)} required>
              {assets.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.asset_type ?? "asset"})
                </option>
              ))}
            </select>
            <select value={plane} onChange={(e) => setPlane(e.target.value as LayerPlane)}>
              {PLANES.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
            <input
              type="number"
              value={zOrder}
              onChange={(e) => setZOrder(Number(e.target.value))}
              aria-label="z-order"
            />
            <button type="submit" disabled={adding || !assetId}>
              {adding ? "Adding..." : "Assign to Shot"}
            </button>
          </form>
        )
      )}

      <div className="rraw-layer-preview" aria-label="2.5D Composition Order">
        <div className="rraw-layer-preview__label">2.5D Depth Stack (Front to Back)</div>
        <div className="rraw-layer-preview__planes">
          {orderedLayers.map((l) => (
            <button
              key={l.id}
              type="button"
              onClick={() => selectLayer(l.id)}
              className={`rraw-plane-chip ${!l.visible ? "is-hidden" : ""} ${activeLayer?.id === l.id ? "is-selected" : ""}`}
              style={{ opacity: l.visible ? Math.max(0.25, Math.min(1, l.opacity)) : 0.35 }}
            >
              <span>{l.layer_plane}</span>
              <strong>{l.asset_name ?? assetNameMap.get(l.asset_id) ?? l.asset_id}</strong>
              <small>z:{l.z_order}</small>
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <p className="rraw-muted">Loading layers...</p>
      ) : orderedLayers.length === 0 ? (
        <div className="rraw-empty">
          <strong>No layers assigned</strong>
          <p>Add assets to begin building this shot.</p>
        </div>
      ) : (
        <div className="rraw-layer-grid">
          <div className="rraw-layer-list">
            {orderedLayers.map((layer) => (
              <div
                key={layer.id}
                className={`rraw-layer-card ${activeLayer?.id === layer.id ? "is-selected" : ""}`}
                onClick={() => selectLayer(layer.id)}
              >
                <div className="rraw-layer-card__top">
                  <strong>{layer.asset_name ?? assetNameMap.get(layer.asset_id) ?? layer.asset_id}</strong>
                  <span>{layer.layer_plane} &middot; z={layer.z_order}</span>
                </div>
                <div className="rraw-layer-card__stats">
                  <span>vis:{layer.visible ? "on" : "off"}</span>
                  <span>x:{Math.round(layer.x)}</span>
                  <span>y:{Math.round(layer.y)}</span>
                  <span>op:{layer.opacity}</span>
                  <span>sc:{layer.scale}</span>
                  <span>rot:{layer.rotation}&deg;</span>
                  <span>par:{layer.parallax}</span>
                </div>
                <div className="rraw-layer-card__actions">
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void handlePatchLayer(layer.id, { visible: !layer.visible });
                    }}
                  >
                    {layer.visible ? "Hide" : "Show"}
                  </button>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void handleDelete(layer);
                    }}
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>

          {activeLayer && (
            <div className="rraw-layer-inspector" key={activeLayer.id}>
              <div className="rraw-layer-inspector-head">
                <h4>Layer Properties</h4>
                <button
                  type="button"
                  onClick={() =>
                    void handlePatchLayer(activeLayer.id, {
                      x: 0,
                      y: 0,
                      scale: 1,
                      rotation: 0,
                      opacity: 1,
                    })
                  }
                >
                  Reset
                </button>
              </div>
              <label>
                Plane
                <select
                  value={activeLayer.layer_plane}
                  onChange={(e) =>
                    void handlePatchLayer(activeLayer.id, { layer_plane: e.target.value as LayerPlane })
                  }
                >
                  {PLANES.map((p) => (
                    <option key={p} value={p}>{p}</option>
                  ))}
                </select>
              </label>
              <NumericLayerField
                label="z-order"
                value={activeLayer.z_order}
                step="1"
                onCommit={(nextVal) => void handlePatchLayer(activeLayer.id, { z_order: nextVal })}
              />
              <NumericLayerField
                label="X Position (px)"
                value={activeLayer.x}
                step="5"
                onCommit={(nextVal) => void handlePatchLayer(activeLayer.id, { x: nextVal })}
              />
              <NumericLayerField
                label="Y Position (px)"
                value={activeLayer.y}
                step="5"
                onCommit={(nextVal) => void handlePatchLayer(activeLayer.id, { y: nextVal })}
              />
              <label>
                Opacity ({activeLayer.opacity})
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={activeLayer.opacity}
                  onChange={(e) => void handlePatchLayer(activeLayer.id, { opacity: Number(e.target.value) })}
                />
              </label>
              <NumericLayerField
                label="Scale"
                value={activeLayer.scale}
                step="0.05"
                onCommit={(nextVal) => void handlePatchLayer(activeLayer.id, { scale: nextVal })}
              />
              <NumericLayerField
                label="Rotation (deg)"
                value={activeLayer.rotation}
                step="1"
                onCommit={(nextVal) => void handlePatchLayer(activeLayer.id, { rotation: nextVal })}
              />
              <NumericLayerField
                label="Parallax"
                value={activeLayer.parallax}
                step="0.05"
                onCommit={(nextVal) => void handlePatchLayer(activeLayer.id, { parallax: nextVal })}
              />
            </div>
          )}
        </div>
      )}
    </section>
  );
};
