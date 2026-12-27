import { ApiHttpError } from "./assets";

const API_BASE = "http://127.0.0.1:8001";

export type LayerPlane = "background" | "midground" | "character" | "foreground" | "overlay";

export interface ShotLayer {
  id: string;
  shot_id: string;
  asset_id: string;
  asset_name?: string | null;
  layer_plane: LayerPlane;
  z_order: number;
  x: number;
  y: number;
  scale: number;
  rotation: number;
  opacity: number;
  parallax: number;
  visible: boolean;
}

export interface CreateShotLayerInput {
  asset_id: string;
  layer_plane: LayerPlane;
  z_order: number;
  x?: number;
  y?: number;
  scale?: number;
  rotation?: number;
  opacity?: number;
  parallax?: number;
  visible?: boolean;
}

export type PatchShotLayerInput = Partial<Omit<CreateShotLayerInput, "asset_id">>;

async function parseLayerResponse<T>(res: Response): Promise<T> {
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
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function fetchShotLayers(shotId: string): Promise<ShotLayer[]> {
  const res = await fetch(`${API_BASE}/api/shots/${encodeURIComponent(shotId)}/layers`);
  const data = await parseLayerResponse<ShotLayer[] | { items: ShotLayer[] }>(res);
  return Array.isArray(data) ? data : data.items;
}

export async function addShotLayer(shotId: string, body: CreateShotLayerInput): Promise<ShotLayer> {
  const res = await fetch(`${API_BASE}/api/shots/${encodeURIComponent(shotId)}/layers`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseLayerResponse<ShotLayer>(res);
}

export async function updateShotLayer(layerId: string, body: PatchShotLayerInput): Promise<ShotLayer> {
  const res = await fetch(`${API_BASE}/api/shot-layers/${encodeURIComponent(layerId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseLayerResponse<ShotLayer>(res);
}

export async function removeShotLayer(layerId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/shot-layers/${encodeURIComponent(layerId)}`, {
    method: "DELETE",
  });
  await parseLayerResponse<void>(res);
}