/**
 * Push notifications on the phone. The permission is asked only when the user taps the card on the
 * notifications screen; after that each sign-in (re)registers the token, so it follows the session.
 * The browser preview and builds without an EAS project id have no push.
 */
import { unwrap } from "@forma/shared/api";
import Constants from "expo-constants";
import type * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import { api } from "./api";

export type PushState = "on" | "off" | "denied" | "unavailable";

// Loaded on use: the browser preview has no push, and Expo Go on Android warns as soon as it loads.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const notifications = () => require("expo-notifications") as typeof Notifications;

const projectId = (): string | undefined =>
  Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId;

export const pushSupported = () => Platform.OS !== "web" && !!projectId();

async function register(): Promise<void> {
  const n = notifications();
  if (Platform.OS === "android")
    await n.setNotificationChannelAsync("default", {
      name: "Bildirimler",
      importance: n.AndroidImportance.DEFAULT,
    });
  const { data } = await n.getExpoPushTokenAsync({ projectId: projectId()! });
  await unwrap(
    api.POST("/api/v1/notifications/devices", {
      body: { token: data, platform: Platform.OS === "ios" ? "ios" : "android" },
    }),
  );
}

export async function pushState(): Promise<PushState> {
  if (!pushSupported()) return "unavailable";
  const p = await notifications().getPermissionsAsync();
  return p.granted ? "on" : p.canAskAgain ? "off" : "denied";
}

/** Asks for the permission and registers the phone. */
export async function enablePush(): Promise<PushState> {
  if (!pushSupported()) return "unavailable";
  const n = notifications();
  // Android 13 shows the permission prompt only once a channel exists.
  if (Platform.OS === "android")
    await n.setNotificationChannelAsync("default", {
      name: "Bildirimler",
      importance: n.AndroidImportance.DEFAULT,
    });
  const p = await n.requestPermissionsAsync();
  if (!p.granted) return p.canAskAgain ? "off" : "denied";
  await register();
  return "on";
}

/** After a sign-in: register again without asking. Failures wait for the next start. */
export async function syncPush(): Promise<void> {
  try {
    if ((await pushState()) === "on") await register();
  } catch {
    // offline, or the push service is unreachable
  }
}

/**
 * Shows pushes that arrive while the app is open and reports taps (also the one that started the
 * app). Returns the cleanup.
 */
export function listenPush(onTap: (data: unknown, title: string) => void, onReceive: () => void) {
  if (!pushSupported()) return () => {};
  const n = notifications();
  n.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: false,
      shouldSetBadge: false,
    }),
  });
  const tapped = (r: Notifications.NotificationResponse) => {
    const content = r.notification.request.content;
    onTap(content.data, content.title ?? "");
    n.clearLastNotificationResponse();
  };
  const first = n.getLastNotificationResponse();
  if (first) tapped(first);
  const taps = n.addNotificationResponseReceivedListener(tapped);
  const arrivals = n.addNotificationReceivedListener(onReceive);
  return () => {
    taps.remove();
    arrivals.remove();
  };
}
