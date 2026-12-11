import { messages } from "@forma/shared/i18n";
import { useRouter } from "expo-router";

import { Button } from "../src/components/Button";
import { Card, Header, Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { useAuth } from "../src/lib/auth";

const t = messages.tr;

/** Account sheet for now: who is signed in, the member ⇄ trainer switch and sign-out (M1 grows it). */
export default function Account() {
  const router = useRouter();
  const { me, mode, canTrain, setMode, logout } = useAuth();
  const toggle = () => {
    setMode(mode === "trainer" ? "member" : "trainer");
    router.replace(mode === "trainer" ? "/" : "/trainer");
  };
  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.nav.profile} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        <Card>
          <Text variant="h3">{me?.user.display_name || me?.user.email}</Text>
          {me?.user.display_name ? <Text tone="secondary">{me.user.email}</Text> : null}
        </Card>
        {canTrain ? (
          <Button label={mode === "trainer" ? t.mobile.toMember : t.mobile.toTrainer} onPress={toggle} />
        ) : null}
        <Button label={t.mobile.designSystem} variant="secondary" onPress={() => router.push("/design")} />
        <Button
          label={t.mobile.signOut}
          variant="ghost"
          onPress={async () => {
            await logout();
            router.replace("/welcome");
          }}
        />
      </Screen>
    </Screen>
  );
}
