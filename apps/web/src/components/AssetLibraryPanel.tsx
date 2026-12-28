import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ApiHttpError,
  type AssetFilters,
  type AssetRecord,
  fetchProjectAssets,
  importAsset,
  updateAsset,
} from "../api/assets";

interface AssetLibraryPanelProps {
  projectId: string;
  selectedAssetId?: string | null;
  onSelectAsset?: (asset: AssetRecord) => void;
  onAssetMutated?: () => void;
  onAssignToShot?: (asset: AssetRecord) => void;
  canAssignToShot?: boolean;
}

type ImportState = "idle" | "validating" | "importing" | "success" | "error";

function formatError(err: unknown, fallback: string): string {
  if (err instanceof ApiHttpError) return `${err.status}: ${err.message}`;
  if (err instanceof Error) return err.message;
  return fallback;
}

function formatBytes(bytes?: number | null): string {
  if (!bytes || bytes <= 0) return "\u2014";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const AssetLibraryPanel: React.FC<AssetLibraryPanelProps> = ({
  projectId,
  selectedAssetId,
  onSelectAsset,
  onAssetMutated,
  onAssignToShot,
  canAssignToShot = false,
}) => {
  const requestSeqRef = React.useRef(0);
  const [assets, setAssets] = useState<AssetRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<AssetFilters>({
    asset_type: "all",
    purpose: "",
    technical_status: "",
    approval_status: "",
  });
  const [search, setSearch] = useState("");
  const [activeId, setActiveId] = useState<string | null>(selectedAssetId ?? null);

  const [sourcePath, setSourcePath] = useState("");
  const [importName, setImportName] = useState("");
  const [importPurpose, setImportPurpose] = useState("background");
  const [importApproval, setImportApproval] = useState<"draft" | "in_review" | "approved" | "rejected">("draft");
  const [importState, setImportState] = useState<ImportState>("idle");
  const [importMessage, setImportMessage] = useState<string | null>(null);

  const [editName, setEditName] = useState("");
  const [editPurpose, setEditPurpose] = useState("");
  const [editApproval, setEditApproval] = useState("draft");
  const [savingEdit, setSavingEdit] = useState(false);
  const [editFeedback, setEditFeedback] = useState<string | null>(null);

  useEffect(() => {
    if (selectedAssetId !== undefined) {
      setActiveId(selectedAssetId);
    }
  }, [selectedAssetId]);

  const loadAssets = useCallback(async () => {
    if (!projectId) {
      setAssets([]);
      return;
    }
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    setError(null);
    try {
      const rows = await fetchProjectAssets(projectId, filters);
      if (reqId === requestSeqRef.current) {
        setAssets(rows);
      }
    } catch (err: unknown) {
      if (reqId === requestSeqRef.current) {
        setError(formatError(err, "Unable to load project assets."));
      }
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, [projectId, filters]);

  useEffect(() => {
    void loadAssets();
  }, [loadAssets]);

  const selectedAsset = useMemo(
    () => assets.find((a) => a.id === activeId) ?? assets[0] ?? null,
    [assets, activeId]
  );

  useEffect(() => {
    if (!selectedAsset) return;
    setEditName(selectedAsset.name);
    setEditPurpose(selectedAsset.purpose ?? "");
    setEditApproval(selectedAsset.approval_status ?? "draft");
    setEditFeedback(null);
  }, [selectedAsset]);

  const visibleAssets = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return assets;
    return assets.filter((a) => {
      const nameMatch = a.name.toLowerCase().includes(q);
      const fileMatch = (a.original_filename ?? "").toLowerCase().includes(q);
      return nameMatch || fileMatch;
    });
  }, [assets, search]);

  const handleSelect = (asset: AssetRecord) => {
    setActiveId(asset.id);
    onSelectAsset?.(asset);
  };

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setImportState("validating");
    setImportMessage(null);
    const trimmedPath = sourcePath.trim();
    if (!trimmedPath) {
      setImportState("error");
      setImportMessage("Enter a local Windows file path (source_path).");
      return;
    }
    const derivedName = importName.trim() || trimmedPath.split(/[\\/]/).pop() || "Imported Asset";

    setImportState("importing");
    try {
      const created = await importAsset(projectId, {
        source_path: trimmedPath,
        name: derivedName,
        purpose: importPurpose.trim() || "reference",
        approval_status: importApproval,
      });
      setSourcePath("");
      setImportName("");
      setImportState("success");
      setImportMessage(`Imported "${created.name}".`);
      await loadAssets();
      setActiveId(created.id);
      onSelectAsset?.(created);
      onAssetMutated?.();
    } catch (err: unknown) {
      setImportState("error");
      setImportMessage(formatError(err, "Import request failed."));
    }
  };

  const handleSaveMetadata = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedAsset) return;
    setSavingEdit(true);
    setEditFeedback(null);
    try {
      const updated = await updateAsset(selectedAsset.id, {
        name: editName.trim() || selectedAsset.name,
        purpose: editPurpose.trim(),
        approval_status: editApproval,
      });
      setAssets((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      setEditFeedback("Metadata saved.");
      onAssetMutated?.();
    } catch (err: unknown) {
      setEditFeedback(formatError(err, "Could not update asset."));
    } finally {
      setSavingEdit(false);
    }
  };

  return (
    <section className="rraw-asset-library" aria-label="Asset Library">
      <div className="rraw-panel-header">
        <div>
          <h2>Asset Library</h2>
          <p className="rraw-muted">Local-first project bin &mdash; source_path import and metadata persistence.</p>
        </div>
        <button type="button" onClick={() => void loadAssets()} disabled={loading}>
          {loading ? "Loading..." : "Refresh"}
        </button>
      </div>

      <div className="rraw-toolbar">
        {(["all", "image", "audio", "video"] as const).map((kind) => (
          <button
            key={kind}
            type="button"
            className={filters.asset_type === kind ? "is-active" : ""}
            onClick={() => setFilters((f: AssetFilters) => ({ ...f, asset_type: kind }))}
          >
            {kind === "all" ? "All" : `${kind[0].toUpperCase()}${kind.slice(1)}s`}
          </button>
        ))}
        <input
          type="search"
          placeholder="Search name or filename..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          value={filters.purpose ?? ""}
          onChange={(e) => setFilters((f: AssetFilters) => ({ ...f, purpose: e.target.value }))}
          aria-label="Filter by purpose"
        >
          <option value="">All Purposes</option>
          <option value="background">background</option>
          <option value="character">character</option>
          <option value="prop">prop</option>
          <option value="reference">reference</option>
        </select>
        <select
          value={filters.technical_status ?? ""}
          onChange={(e) => setFilters((f: AssetFilters) => ({ ...f, technical_status: e.target.value }))}
          aria-label="Filter by technical status"
        >
          <option value="">All Tech Status</option>
          <option value="ok">ok</option>
          <option value="missing">missing</option>
        </select>
        <select
          value={filters.approval_status ?? ""}
          onChange={(e) => setFilters((f: AssetFilters) => ({ ...f, approval_status: e.target.value }))}
          aria-label="Filter by approval status"
        >
          <option value="">All Approvals</option>
          <option value="draft">draft</option>
          <option value="in_review">in_review</option>
          <option value="approved">approved</option>
          <option value="rejected">rejected</option>
        </select>
      </div>

      <form className="rraw-import-bar" onSubmit={(e) => void handleImport(e)}>
        <input
          type="text"
          placeholder="Local path (e.g. D:\Assets\bg_01.png)"
          value={sourcePath}
          onChange={(e) => setSourcePath(e.target.value)}
          required
        />
        <input
          type="text"
          placeholder="Asset name (optional)"
          value={importName}
          onChange={(e) => setImportName(e.target.value)}
        />
        <input
          type="text"
          placeholder="Purpose"
          value={importPurpose}
          onChange={(e) => setImportPurpose(e.target.value)}
        />
        <select
          value={importApproval}
          onChange={(e) =>
            setImportApproval(e.target.value as "draft" | "in_review" | "approved" | "rejected")
          }
        >
          <option value="draft">draft</option>
          <option value="in_review">in_review</option>
          <option value="approved">approved</option>
          <option value="rejected">rejected</option>
        </select>
        <button type="submit" disabled={importState === "importing"}>
          {importState === "importing" ? "Importing..." : "Import Asset"}
        </button>
        {importMessage && (
          <span className={`rraw-status rraw-status--${importState}`}>{importMessage}</span>
        )}
      </form>

      {error && <div className="rraw-error-banner">{error}</div>}

      <div className="rraw-asset-grid">
        <div className="rraw-asset-list">
          {!loading && visibleAssets.length === 0 ? (
            <div className="rraw-empty">
              <strong>No assets yet</strong>
              <p>Import your first background, character, prop, or reference.</p>
            </div>
          ) : (
            visibleAssets.map((asset) => {
              const isMissing = asset.technical_status === "missing";
              return (
                <button
                  key={asset.id}
                  type="button"
                  className={`rraw-asset-row ${selectedAsset?.id === asset.id ? "is-selected" : ""}`}
                  onClick={() => handleSelect(asset)}
                >
                  <div className="rraw-asset-row__title">
                    <span>{asset.name}</span>
                    {isMissing && <span className="rraw-badge-warn">Source file missing</span>}
                  </div>
                  <div className="rraw-asset-row__meta">
                    <span>{asset.original_filename ?? "\u2014"}</span>
                    <span>{asset.asset_type ?? "asset"}</span>
                    <span>{asset.purpose ?? "\u2014"}</span>
                    <span>{asset.approval_status}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        <aside className="rraw-asset-details">
          {!selectedAsset ? (
            <div className="rraw-empty">Select an asset to inspect metadata.</div>
          ) : (
            <>
              <div className="rraw-details-head">
                <h3>Asset Details</h3>
                {onAssignToShot && (
                  <button
                    type="button"
                    className="rraw-assign-button"
                    disabled={!canAssignToShot}
                    title={canAssignToShot ? "Bind this asset to the active shot layer stack" : "Select or save a shot first"}
                    onClick={() => onAssignToShot(selectedAsset)}
                  >
                    + Stage in Shot
                  </button>
                )}
              </div>
              <div className="rraw-preview-placeholder">
                <span>Preview unavailable (local path only)</span>
              </div>
              {selectedAsset.technical_status === "missing" && (
                <div className="rraw-warn-banner">Source file missing &mdash; verify local path before compositing.</div>
              )}
              <dl className="rraw-meta-list">
                <div><dt>Type</dt><dd>{selectedAsset.asset_type ?? "\u2014"}</dd></div>
                <div><dt>Technical Status</dt><dd>{selectedAsset.technical_status}</dd></div>
                <div><dt>Original Filename</dt><dd>{selectedAsset.original_filename ?? "\u2014"}</dd></div>
                <div>
                  <dt>Dimensions</dt>
                  <dd>
                    {selectedAsset.width && selectedAsset.height
                      ? `${selectedAsset.width} x ${selectedAsset.height}`
                      : "\u2014"}
                  </dd>
                </div>
                <div>
                  <dt>Duration</dt>
                  <dd>{selectedAsset.duration_seconds != null ? `${selectedAsset.duration_seconds}s` : "\u2014"}</dd>
                </div>
                <div><dt>File Size</dt><dd>{formatBytes(selectedAsset.file_size_bytes)}</dd></div>
                <div><dt>Source Type</dt><dd>{selectedAsset.source_type ?? "local"}</dd></div>
                <div>
                  <dt>Provider / Model</dt>
                  <dd>{[selectedAsset.provider, selectedAsset.model].filter(Boolean).join(" / ") || "\u2014"}</dd>
                </div>
              </dl>

              <form className="rraw-edit-form" onSubmit={(e) => void handleSaveMetadata(e)}>
                <h4>Edit Metadata</h4>
                <label>
                  Name
                  <input value={editName} onChange={(e) => setEditName(e.target.value)} />
                </label>
                <label>
                  Purpose
                  <input value={editPurpose} onChange={(e) => setEditPurpose(e.target.value)} />
                </label>
                <label>
                  Approval Status
                  <select value={editApproval} onChange={(e) => setEditApproval(e.target.value)}>
                    <option value="draft">draft</option>
                    <option value="in_review">in_review</option>
                    <option value="approved">approved</option>
                    <option value="rejected">rejected</option>
                  </select>
                </label>
                <button type="submit" disabled={savingEdit}>
                  {savingEdit ? "Saving..." : "Save Changes"}
                </button>
                {editFeedback && <p className="rraw-muted">{editFeedback}</p>}
              </form>
            </>
          )}
        </aside>
      </div>
    </section>
  );
};