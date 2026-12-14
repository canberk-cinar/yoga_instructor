/** Where a trainer notification lands: trainer mode first (the tabs are gated by it), then the tab. */
import { Redirect, useLocalSearchParams } from "expo-router";
import { useEffect } from "react";

import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { useAuth } from "../src/lib/auth";

function Open() {
  const { to } = useLocalSearchParams<{ to?: string }>();
  const { mode, canTrain, setMode } = useAuth();
  useEffect(() => {
    if (canTrain) setMode("trainer");
  }, [canTrain, setMode]);
  // Not (or no longer) a trainer: the profile shows where the application stands.
  if (!canTrain) return <Redirect href="/profile" />;
  if (mode !== "trainer") return <StateScreen kind="loading" />;
  const target = to === "portfolio" ? "/trainer/portfolio" : to === "shorts" ? "/shorts" : "/trainer";
  return <Redirect href={target} />;
}

export default function OpenTrainer() {
  return (
    <RequireAccount>
      <Open />
    </RequireAccount>
  );
}
