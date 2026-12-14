/**
 * MapLibre with the same OpenStreetMap tiles as the web. The map is a native module: Expo Go does not
 * have it, so it is loaded only when drawn and the gym list below stands in.
 */
import { type Bbox, MAP_CENTER, OSM_STYLE } from "@forma/shared/domain";
import type * as MapLibre from "@maplibre/maplibre-react-native";
import Constants from "expo-constants";
import { Pressable, StyleSheet, View } from "react-native";

import { Text } from "../components/Text";
import { useT } from "../lib/auth";
import { useTheme } from "../theme";
import type { GymMapProps } from "./mapTypes";

function load(): typeof MapLibre | null {
  if (Constants.executionEnvironment === "storeClient") return null; // Expo Go
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports -- loaded only where it exists
    return require("@maplibre/maplibre-react-native") as typeof MapLibre;
  } catch {
    return null;
  }
}

export function GymMap({ points, selected, onSelect, onMove, label }: GymMapProps) {
  const t = useT();
  const { c } = useTheme();
  const lib = load();
  if (!lib)
    return (
      <View style={[styles.missing, { backgroundColor: c.subtle }]}>
        <Text variant="label" tone="secondary">
          {t.mobile.mapUnavailable}
        </Text>
      </View>
    );
  const { Map, Camera, Marker } = lib;
  return (
    <Map
      style={styles.map}
      mapStyle={OSM_STYLE}
      accessibilityLabel={label}
      onRegionDidChange={(event) => {
        const [west, south, east, north] = event.nativeEvent.bounds;
        onMove([south, west, north, east] satisfies Bbox);
      }}
    >
      <Camera initialViewState={{ center: MAP_CENTER, zoom: 13 }} />
      {points.map((p) => {
        const on = p.id === selected;
        return (
          <Marker key={p.id} id={p.id} lngLat={[p.lon, p.lat]}>
            <Pressable
              onPress={() => onSelect(p.id)}
              accessibilityRole="button"
              accessibilityLabel={p.name}
              accessibilityState={{ selected: on }}
              hitSlop={12}
              style={[styles.pin, on ? styles.pinOn : null, { backgroundColor: on ? c.brandDark : c.brand }]}
            />
          </Marker>
        );
      })}
    </Map>
  );
}

const styles = StyleSheet.create({
  map: { height: 300 },
  missing: { paddingHorizontal: 20, paddingVertical: 14, marginTop: 8 },
  pin: { width: 18, height: 18, borderRadius: 999, borderWidth: 2, borderColor: "#FFFFFF" },
  pinOn: { width: 26, height: 26 },
});
