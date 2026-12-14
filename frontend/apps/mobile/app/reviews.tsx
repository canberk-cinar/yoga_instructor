/** MobileTrainerReviews: what members wrote after their lessons. */
import { fill } from "@forma/shared/i18n";

import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Text } from "../src/components/Text";
import { useAuth, useLocale, useT } from "../src/lib/auth";
import { ReviewList, useReviews } from "../src/trainer/Reviews";

function Reviews() {
  const t = useT();
  const locale = useLocale();
  const id = useAuth().me?.user.user_id;
  const reviews = useReviews(id);
  const r = reviews.data;
  return (
    <Page title={t.mobile.myReviews}>
      {!r ? (
        <StateScreen kind={reviews.isError ? "error" : "loading"} onAction={() => void reviews.refetch()} />
      ) : null}
      {r?.average ? (
        <Text variant="h2">
          {fill(t.booking.ratingLine, {
            avg: r.average.toLocaleString(locale),
            count: r.count,
            lessons: r.lessons,
          })}
        </Text>
      ) : null}
      {r && id ? <ReviewList id={id} /> : null}
    </Page>
  );
}

export default function ReviewsScreen() {
  return (
    <RequireAccount>
      <Reviews />
    </RequireAccount>
  );
}
