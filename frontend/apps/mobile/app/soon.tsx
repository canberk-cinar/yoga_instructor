import { useLocalSearchParams, useRouter } from "expo-router";

import { StateScreen } from "../src/components/StateScreen";
import { Header, Screen } from "../src/components/Surface";
import { useT } from "../src/lib/auth";

/** A menu row whose screen arrives in a later mobile phase. */
export default function Soon() {
  const t = useT();
  const router = useRouter();
  const { title = "" } = useLocalSearchParams<{ title?: string }>();
  return (
    <Screen padded={false} scroll={false}>
      <Header title={title} onBack={() => router.back()} backLabel={t.mobile.back} />
      <StateScreen kind="soon" />
    </Screen>
  );
}
