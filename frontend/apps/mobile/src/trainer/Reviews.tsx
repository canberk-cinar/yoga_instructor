/** A trainer's reviews: on the public portfolio and on the trainer's own screen. */
import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { View } from "react-native";

import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";

export function useReviews(id: string | undefined) {
  return useQuery({
    queryKey: ["reviews", id],
    enabled: !!id,
    queryFn: () =>
      unwrap(api.GET("/api/v1/trainers/{trainer_id}/reviews", { params: { path: { trainer_id: id! } } })),
  });
}

export function ReviewList({ id }: { id: string }) {
  const t = useT();
  const reviews = useReviews(id);
  if (!reviews.data) return null;
  return (
    <Card>
      <Text variant="h3">{t.booking.reviews}</Text>
      {!reviews.data.items.length ? <Text tone="secondary">{t.booking.reviewsEmpty}</Text> : null}
      {reviews.data.items.map((r) => (
        <View key={r.review_id}>
          <Text
            variant="bodyStrong"
            accessibilityLabel={`${r.author}, ${fill(t.booking.star, { n: r.rating })}`}
          >
            {"★".repeat(r.rating)} {r.author}
          </Text>
          {r.comment ? <Text tone="body">{r.comment}</Text> : null}
        </View>
      ))}
    </Card>
  );
}
