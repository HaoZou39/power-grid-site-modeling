export interface BuildingCluster {
  id: string;
  rings: [number, number][][];
  area_m2: number;
  coverage: number;
  patches: number;
}
export interface ClusterParameters {
  cell_m: number;
  gap_m: number;
  min_patches: number;
  min_patch_m2: number;
  min_coverage: number;
  min_neighborhood_coverage: number;
}
export interface BuildingClusterPin {
  digest: string;
  source: { scene_revision: string; frame_id: string | null };
  parameters: ClusterParameters;
  zones: BuildingCluster[];
}
export interface ClusterReview {
  pin: BuildingClusterPin | null;
  revision: string | null;
  needs_review: boolean;
}
export type ClusterState = ClusterReview & { defaults: ClusterParameters };
export type ClusterPreview = ClusterReview & { generation: string; parameters: ClusterParameters; zones: BuildingCluster[] };
export type ClusterOverlay = { zone: BuildingCluster; stage: "candidate" | "selected" | "active"; pendingRemoval: boolean; selectable: boolean };
