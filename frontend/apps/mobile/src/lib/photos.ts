/**
 * Progress photos on the phone. Picking goes through the system camera or gallery; the upload is a
 * multipart request and the download needs the bearer token, so a photo is never a public URL.
 */
import { unwrap } from "@forma/shared/api";
import { File } from "expo-file-system";
import * as ImagePicker from "expo-image-picker";
import { Platform } from "react-native";

import { api } from "./api";
import { localDay } from "./format";

export type PhotoSource = "camera" | "library";
export interface Picked {
  uri: string;
  /** The day it was taken: from the photo's EXIF when the picker gives it, else today. */
  takenOn: string;
}

const OPTIONS: ImagePicker.ImagePickerOptions = {
  mediaTypes: ["images"],
  quality: 0.85,
  exif: true,
  // iOS would hand over HEIC originals, which the API does not accept.
  preferredAssetRepresentationMode: ImagePicker.UIImagePickerPreferredAssetRepresentationMode.Compatible,
};

export function takenOn(exif: Record<string, unknown> | null | undefined, today = localDay()): string {
  const raw = String(exif?.DateTimeOriginal ?? exif?.DateTime ?? "");
  const m = /^(\d{4}):(\d{2}):(\d{2})/.exec(raw);
  const day = m ? `${m[1]}-${m[2]}-${m[3]}` : today;
  return day > today || day < "2000-01-01" ? today : day;
}

/** "denied" without the camera permission; null when the user closed the picker. */
export async function pickPhoto(source: PhotoSource): Promise<Picked | "denied" | null> {
  if (source === "camera") {
    const permission = await ImagePicker.requestCameraPermissionsAsync();
    if (!permission.granted) return "denied";
  }
  const result =
    source === "camera"
      ? await ImagePicker.launchCameraAsync(OPTIONS)
      : await ImagePicker.launchImageLibraryAsync(OPTIONS);
  const asset = result.canceled ? undefined : result.assets[0];
  return asset ? { uri: asset.uri, takenOn: takenOn(asset.exif) } : null;
}

export async function uploadPhoto(photo: Picked, pose: "front" | "side" | "back") {
  const form = new FormData();
  // Expo's fetch sends file objects, not React Native's {uri}; the browser preview needs a Blob.
  if (Platform.OS === "web") {
    form.append("file", await (await fetch(photo.uri)).blob(), "photo.jpg");
  } else {
    form.append("file", new File(photo.uri) as unknown as Blob);
  }
  form.append("taken_on", photo.takenOn);
  form.append("pose", pose);
  return unwrap(
    api.POST("/api/v1/progress/photos", {
      body: form as never,
      bodySerializer: (b) => b as unknown as FormData,
      // The boundary is set by fetch itself (the client defaults to JSON).
      headers: { "Content-Type": null },
    }),
  );
}

export function base64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let text = "";
  for (let i = 0; i < bytes.length; i += 0x8000)
    text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(text);
}

/** The photo as a data URI: kept in memory only, nothing is written to the phone's cache. */
export async function loadPhoto(id: string): Promise<string> {
  const data = await unwrap(
    api.GET("/api/v1/progress/photos/{photo_id}/file", {
      params: { path: { photo_id: id } },
      parseAs: "arrayBuffer",
    }),
  );
  return `data:image/jpeg;base64,${base64(data as unknown as ArrayBuffer)}`;
}
