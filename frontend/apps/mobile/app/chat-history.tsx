import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";

import { MenuList } from "../src/components/MenuList";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Header, Screen } from "../src/components/Surface";
import { api } from "../src/lib/api";
import { useAuth, useT } from "../src/lib/auth";

/** Past chats with the current coach; opening one loads its stored (masked) history into the chat tab. */
function History() {
  const t = useT();
  const router = useRouter();
  const { me } = useAuth();
  const slug = me?.profile.coach ?? "lina";
  const threads = useQuery({
    queryKey: ["threads", slug],
    queryFn: () => unwrap(api.GET("/api/v1/chat/threads", { params: { query: { coach: slug } } })),
  });
  const when = (iso: string) =>
    new Date(iso).toLocaleString("tr-TR", {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.chat.history} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        {threads.isPending ? <StateScreen kind="loading" compact /> : null}
        {threads.isError ? (
          <StateScreen kind="error" compact onAction={() => void threads.refetch()} />
        ) : null}
        {threads.data && !threads.data.length ? (
          <StateScreen kind="empty" compact title={t.mobile.historyEmpty} />
        ) : null}
        {threads.data?.length ? (
          <MenuList
            items={threads.data.map((th) => ({
              label: when(th.last_seen_at),
              onPress: () => {
                router.back();
                router.navigate({ pathname: "/coach", params: { thread: th.thread_id } });
              },
            }))}
          />
        ) : null}
      </Screen>
    </Screen>
  );
}

export default function ChatHistory() {
  return (
    <RequireAccount>
      <History />
    </RequireAccount>
  );
}
