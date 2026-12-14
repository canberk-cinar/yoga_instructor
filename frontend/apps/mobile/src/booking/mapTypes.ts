import type { Bbox } from "@forma/shared/domain";

export interface GymMapProps {
  points: Array<{ id: string; name: string; lat: number; lon: number }>;
  selected: string | null;
  onSelect: (id: string) => void;
  onMove: (bbox: Bbox) => void;
  label: string;
}
