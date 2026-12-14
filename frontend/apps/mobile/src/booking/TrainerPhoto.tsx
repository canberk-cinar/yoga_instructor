/** The portfolio photo comes from an authenticated endpoint: fetched and kept as a data URI. */
import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";
import { Image, View } from "react-native";

import { Text } from "../components/Text";
import { api } from "../lib/api";
import { base64 } from "../lib/photos";
import { useTheme } from "../theme";

export function TrainerPhoto({
  id,
  name,
  hasPhoto,
  size = 56,
}: {
  id: string;
  name: string;
  hasPhoto: boolean;
  size?: number;
}) {
  const { c } = useTheme();
  const photo = useQuery({
    queryKey: ["trainer-photo", id],
    enabled: hasPhoto,
    staleTime: 5 * 60_000,
    queryFn: async () => {
      const data = await unwrap(
        api.GET("/api/v1/trainers/{trainer_id}/photo", {
          params: { path: { trainer_id: id } },
          parseAs: "arrayBuffer",
        }),
      );
      return `data:image/jpeg;base64,${base64(data as unknown as ArrayBuffer)}`;
    },
  });
  const box = { width: size, height: size, borderRadius: size / 3 };
  if (photo.data) return <Image source={{ uri: photo.data }} style={box} accessibilityLabel={name} />;
  return (
    <View
      style={[box, { backgroundColor: c.brandLight, alignItems: "center", justifyContent: "center" }]}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <Text variant="h2" color={c.brandOnLight}>
        {name.trim()[0]?.toLocaleUpperCase("tr") ?? "?"}
      </Text>
    </View>
  );
}
