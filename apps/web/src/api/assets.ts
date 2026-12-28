const API_BASE = "http://127.0.0.1:8001";

export interface AssetRecord {
  id: string;
  project_id: string;
  name: string;
  original_filename?: string | null;
  source_path?: string | null;
  file_path?: string | null;
  asset_type?: string | null;
  purpose?: string | null;
  technical_status: string;
  approval_status: string;
  width?: number | null;
  height?: number | null;
  duration_seconds?: number | null;
  file_size_bytes?: number | null;
  source_type?: string | null;
  provider?: string | null;
  model?: string | null;
}

export interface AssetFilters {
  asset_type?: string;
  purpose?: string;
  technical_status?: string;
  approval_status?: string;
}

export interface ImportAssetInput {
  source_path: string;
  name: string;
  purpose: string;
  approval_status: "draft" | "in_review" | "approved" | "rejected";
}

export class ApiHttpError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function readJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = res.statusText || `HTTP ${res.status}`;
    try {
      const err = (await res.json()) as { detail?: string; message?: string };
      msg = err.detail ?? err.message ?? msg;
    } catch {
      // ignore non-JSON body
    }
    throw new ApiHttpError(res.status, msg);
  }
  return (await res.json()) as T;
}

export async function fetchProjectAssets(projectId: string, filters: AssetFilters = {}): Promise<AssetRecord[]> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) {
    if (v && v !== "all") qs.set(k, v);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await fetch(`${API_BASE}/api/projects/${encodeURIComponent(projectId)}/assets${suffix}`);
  const data = await readJson<AssetRecord[] | { items: AssetRecord[] }>(res);
  return Array.isArray(data) ? data : data.items;
}

export async function importAsset(projectId: string, body: ImportAssetInput): Promise<AssetRecord> {
  const res = await fetch(`${API_BASE}/api/projects/${encodeURIComponent(projectId)}/assets/import`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return readJson<AssetRecord>(res);
}

export async function fetchAsset(assetId: string): Promise<AssetRecord> {
  const res = await fetch(`${API_BASE}/api/assets/${encodeURIComponent(assetId)}`);
  return readJson<AssetRecord>(res);
}

export async function updateAsset(
  assetId: string,
  body: { name?: string; purpose?: string; approval_status?: string }
): Promise<AssetRecord> {
  const res = await fetch(`${API_BASE}/api/assets/${encodeURIComponent(assetId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return readJson<AssetRecord>(res);
}