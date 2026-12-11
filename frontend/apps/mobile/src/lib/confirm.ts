import { Alert, Platform } from "react-native";

/**
 * Asks before a destructive step (withdraw consent, end a session). A native alert on the phone;
 * the browser preview has no Alert, so it uses window.confirm there.
 */
export function confirm(message: string, ok: string, cancel: string): Promise<boolean> {
  if (Platform.OS === "web") return Promise.resolve(globalThis.confirm?.(message) ?? false);
  return new Promise((resolve) =>
    Alert.alert(
      "",
      message,
      [
        { text: cancel, style: "cancel", onPress: () => resolve(false) },
        { text: ok, style: "destructive", onPress: () => resolve(true) },
      ],
      { cancelable: true, onDismiss: () => resolve(false) },
    ),
  );
}
