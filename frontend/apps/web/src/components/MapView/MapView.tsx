import "maplibre-gl/dist/maplibre-gl.css";

import maplibregl, { type Map as MlMap, type Marker } from "maplibre-gl";
import { useEffect, useRef } from "react";

export interface MapPoint {
  id: string;
  name: string;
  lat: number;
  lon: number;
}
export type Bbox = [south: number, west: number, north: number, east: number];

/** OpenStreetMap raster tiles. Fine for development; production needs a tile provider (the public
 * tile server's usage policy does not cover app traffic). */
const STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 19,
      attribution: "© OpenStreetMap katkıcıları",
    },
  },
  layers: [{ id: "osm", type: "raster", source: "osm" }],
};

/** Design: WebMap. Markers are real buttons (keyboard + screen reader); the list beside the map
 * offers the same choices. Default export: loaded lazily, only on Explore. */
export default function MapView({
  points,
  selected,
  onSelect,
  onMove,
  center,
  label,
}: {
  points: MapPoint[];
  selected: string | null;
  onSelect: (id: string) => void;
  onMove: (bbox: Bbox) => void;
  center: [lon: number, lat: number];
  label: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const markers = useRef<Marker[]>([]);
  const moveRef = useRef(onMove);
  const selectRef = useRef(onSelect);
  useEffect(() => {
    moveRef.current = onMove;
    selectRef.current = onSelect;
  });

  useEffect(() => {
    if (!box.current) return;
    const m = new maplibregl.Map({
      container: box.current,
      style: STYLE,
      center,
      zoom: 13,
      attributionControl: { compact: false },
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const report = () => {
      const b = m.getBounds();
      moveRef.current([b.getSouth(), b.getWest(), b.getNorth(), b.getEast()]);
    };
    m.on("load", report);
    m.on("moveend", report);
    map.current = m;
    return () => {
      m.remove();
      map.current = null;
    };
    // the map is created once; `center` only seeds it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    markers.current.forEach((mk) => mk.remove());
    markers.current = points.map((p) => {
      const el = document.createElement("button");
      el.type = "button";
      el.setAttribute("aria-label", p.name);
      el.setAttribute("aria-pressed", String(p.id === selected));
      const on = p.id === selected;
      Object.assign(el.style, {
        width: on ? "22px" : "16px",
        height: on ? "22px" : "16px",
        borderRadius: "999px",
        border: "2px solid #fff",
        background: on ? "#0E3B30" : "#1E6F5C",
        boxShadow: "0 1px 4px rgba(0,0,0,.3)",
        cursor: "pointer",
        padding: "0",
      });
      el.addEventListener("click", () => selectRef.current(p.id));
      return new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).addTo(m);
    });
  }, [points, selected]);

  return (
    <div
      ref={box}
      role="region"
      aria-label={label}
      style={{ width: "100%", height: "100%", minHeight: 420, borderRadius: 20, overflow: "hidden" }}
    />
  );
}
