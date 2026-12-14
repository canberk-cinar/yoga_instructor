/** A 9:16 player for a signed video link; with `start`/`end` it loops that range. */
import { useVideoPlayer, VideoView } from "expo-video";
import { useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";

import { radius } from "../theme";
import { apiUrl } from "./upload";

export function Preview({
  path,
  label,
  start = 0,
  end,
  muted = false,
}: {
  path: string;
  label: string;
  start?: number;
  end?: number;
  muted?: boolean;
}) {
  // Each refetch signs a new link; keeping the first one stops the player from reloading.
  const [url] = useState(() => apiUrl(path));
  const player = useVideoPlayer(url, (p) => {
    p.muted = muted;
    p.timeUpdateEventInterval = 0.25;
  });
  useEffect(() => {
    player.seekBy(start - player.currentTime);
    if (end === undefined) return;
    const sub = player.addListener("timeUpdate", ({ currentTime }) => {
      if (currentTime >= end || currentTime < start - 0.5) player.seekBy(start - currentTime);
    });
    return () => sub.remove();
  }, [player, start, end]);
  return (
    <View accessibilityLabel={label} style={styles.frame}>
      <VideoView player={player} style={styles.video} contentFit="cover" nativeControls />
    </View>
  );
}

const styles = StyleSheet.create({
  frame: {
    width: 220,
    aspectRatio: 9 / 16,
    alignSelf: "center",
    borderRadius: radius.inner,
    overflow: "hidden",
    backgroundColor: "#000000",
  },
  video: { flex: 1 },
});
