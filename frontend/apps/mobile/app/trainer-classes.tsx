/** MobileTrainerGroup: open a class, then remind, cancel, take attendance, enter the room. */
import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";

import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import { ManagedClass } from "../src/trainer/ManagedClass";
import { NewClass } from "../src/trainer/NewClass";

function Classes() {
  const t = useT();
  const q = useQuery({
    queryKey: ["trainer-classes"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/classes")),
  });
  return (
    <Page title={t.live.groupsTitle}>
      <NewClass />
      <Text variant="h3">{t.live.myClasses}</Text>
      {q.isPending ? <StateScreen kind="loading" compact /> : null}
      {q.isError ? <StateScreen kind="error" compact onAction={() => void q.refetch()} /> : null}
      {q.data && !q.data.length ? <Text tone="secondary">{t.live.noClasses}</Text> : null}
      {q.data?.map((c) => (
        <ManagedClass key={c.class_id} id={c.class_id} />
      ))}
    </Page>
  );
}

export default function TrainerClassesScreen() {
  return (
    <RequireAccount>
      <Classes />
    </RequireAccount>
  );
}
