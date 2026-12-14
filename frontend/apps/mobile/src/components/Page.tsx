/** An inner screen: the white header with the back button over a scrolling body. */
import { useRouter } from "expo-router";
import type { ReactNode } from "react";

import { useT } from "../lib/auth";
import { Header, Screen } from "./Surface";

export function Page({ title, children }: { title: string; children: ReactNode }) {
  const t = useT();
  const router = useRouter();
  return (
    <Screen padded={false} scroll={false}>
      <Header title={title} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>{children}</Screen>
    </Screen>
  );
}
