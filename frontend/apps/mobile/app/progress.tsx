import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";

import { Segmented } from "../src/components/Form";
import { RequireAccount } from "../src/components/RequireAccount";
import { Header, Screen } from "../src/components/Surface";
import { useT } from "../src/lib/auth";
import { Body } from "../src/progress/Body";
import { HealthGate } from "../src/progress/HealthGate";
import { Photos } from "../src/progress/Photos";
import { Records } from "../src/progress/Records";
import { Weekly } from "../src/progress/Weekly";

const TABS = ["week", "body", "records", "photos"] as const;
type Tab = (typeof TABS)[number];

/** MobileProgress (ProgressTracker). */
function Progress() {
  const t = useT();
  const router = useRouter();
  const params = useLocalSearchParams<{ tab?: string }>();
  const [tab, setTab] = useState<Tab>(TABS.find((k) => k === params.tab) ?? "week");
  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.progress.badge} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        <Segmented
          label={t.progress.badge}
          value={tab}
          onChange={setTab}
          options={[
            ["week", t.mobile.tabWeekShort],
            ["body", t.progress.tabBody],
            ["records", t.progress.tabRecords],
            ["photos", t.progress.tabPhotos],
          ]}
        />
        {tab === "week" ? <Weekly /> : null}
        {tab === "body" ? (
          <HealthGate>
            <Body />
          </HealthGate>
        ) : null}
        {tab === "records" ? <Records /> : null}
        {tab === "photos" ? (
          <HealthGate>
            <Photos />
          </HealthGate>
        ) : null}
      </Screen>
    </Screen>
  );
}

export default function ProgressScreen() {
  return (
    <RequireAccount>
      <Progress />
    </RequireAccount>
  );
}
