import { Inter_400Regular, Inter_500Medium, Inter_600SemiBold, useFonts } from "@expo-google-fonts/inter";
import { QueryClientProvider } from "@tanstack/react-query";
import { Stack, useRouter } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { StateScreen } from "../src/components/StateScreen";
import { makeQueryClient } from "../src/lib/api";
import { AuthProvider, useAuth } from "../src/lib/auth";
import { useRefreshInbox } from "../src/lib/inbox";
import { screenFor } from "../src/lib/links";
import { listenPush, syncPush } from "../src/lib/push";
import { type ThemePreference, ThemeProvider, useTheme } from "../src/theme";

export default function RootLayout() {
  const [fontsLoaded] = useFonts({ Inter_400Regular, Inter_500Medium, Inter_600SemiBold });
  const [client] = useState(makeQueryClient);
  if (!fontsLoaded) return null; // the native splash stays up meanwhile
  return (
    <SafeAreaProvider>
      <QueryClientProvider client={client}>
        <ThemeProvider>
          <AuthProvider>
            <Shell />
          </AuthProvider>
        </ThemeProvider>
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}

function Shell() {
  const { scheme, c, setPreference } = useTheme();
  const { status, me, offline, reconnect } = useAuth();
  const theme = me?.profile.theme;
  useEffect(() => {
    // The account's theme setting (web and phone share it) overrides the phone's.
    setPreference(theme === "light" || theme === "dark" ? (theme as ThemePreference) : "system");
  }, [theme, setPreference]);
  const router = useRouter();
  const refreshInbox = useRefreshInbox();
  const userId = me?.user.user_id;
  useEffect(() => {
    // Push waits for a signed-in account: the token belongs to that session.
    if (!userId || offline) return;
    void syncPush();
    return listenPush(
      (data) => router.push(screenFor((data as { link?: unknown } | null)?.link)),
      () => void refreshInbox(),
    );
  }, [userId, offline, router, refreshInbox]);
  return (
    <>
      <StatusBar style={scheme === "dark" ? "light" : "dark"} />
      {status === "loading" ? (
        <StateScreen kind="loading" />
      ) : status === "offline" ? (
        <StateScreen kind="offline" onAction={() => void reconnect()} />
      ) : (
        <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: c.page } }} />
      )}
    </>
  );
}
