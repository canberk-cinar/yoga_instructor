/**
 * Lesson videos: picked from the gallery or recorded, streamed from disk to the API (up to 500 MB,
 * never held in memory), and finished clips downloaded to the share sheet. Both cache copies are
 * deleted afterwards: the videos may show members.
 */
import { ApiError, unwrap } from "@forma/shared/api";
import { File, Paths, UploadType } from "expo-file-system";
import * as ImagePicker from "expo-image-picker";
import * as Sharing from "expo-sharing";
import { Platform } from "react-native";

import { api, baseUrl, session } from "../lib/api";
import type { PhotoSource } from "../lib/photos";

export const apiUrl = (path: string) => (path.startsWith("http") ? path : `${baseUrl}${path}`);

export interface Video {
  uri: string;
  name: string;
  size: number | null;
  mimeType: string;
}

const OPTIONS: ImagePicker.ImagePickerOptions = {
  mediaTypes: ["videos"],
  // iOS would otherwise hand over HEVC originals that browsers cannot play.
  preferredAssetRepresentationMode: ImagePicker.UIImagePickerPreferredAssetRepresentationMode.Compatible,
};

/** "denied" without the camera permission; null when the picker was closed. */
export async function pickVideo(source: PhotoSource): Promise<Video | "denied" | null> {
  if (source === "camera") {
    const permission = await ImagePicker.requestCameraPermissionsAsync();
    if (!permission.granted) return "denied";
  }
  const result =
    source === "camera"
      ? await ImagePicker.launchCameraAsync(OPTIONS)
      : await ImagePicker.launchImageLibraryAsync(OPTIONS);
  const asset = result.canceled ? undefined : result.assets[0];
  if (!asset) return null;
  return {
    uri: asset.uri,
    name: asset.fileName ?? "video.mp4",
    size: asset.fileSize ?? null,
    mimeType: asset.mimeType ?? "video/mp4",
  };
}

function discard(uri: string) {
  try {
    new File(uri).delete();
  } catch {
    // The system clears its cache anyway.
  }
}

const detail = (body: string) => {
  try {
    return (JSON.parse(body) as { detail?: unknown }).detail;
  } catch {
    return body;
  }
};

export async function uploadVideo(video: Video, title: string, onProgress: (pct: number) => void) {
  if (Platform.OS === "web") {
    // The browser preview: a plain request, without progress.
    const form = new FormData();
    form.append("title", title);
    form.append("file", await (await fetch(video.uri)).blob(), video.name);
    return unwrap(
      api.POST("/api/v1/trainer/shorts/sources", {
        body: form as never,
        bodySerializer: (b) => b as unknown as FormData,
        headers: { "Content-Type": null },
      }),
    );
  }
  // The native upload does not pass through the API client: start it with a full-length token.
  await session.refresh();
  const task = new File(video.uri).createUploadTask(`${baseUrl}/api/v1/trainer/shorts/sources`, {
    uploadType: UploadType.MULTIPART,
    fieldName: "file",
    mimeType: video.mimeType,
    parameters: { title },
    headers: { Authorization: `Bearer ${session.accessToken}` },
    onProgress: ({ bytesSent, totalBytes }) => {
      if (totalBytes > 0) onProgress(Math.min(100, Math.round((bytesSent / totalBytes) * 100)));
    },
  });
  const res = await task.uploadAsync();
  if (res.status < 200 || res.status >= 300) throw new ApiError(res.status, detail(res.body), null);
  discard(video.uri); // only once it arrived, so a failed upload can be retried
  return JSON.parse(res.body) as { source_id?: string };
}

/** A publishable clip to the share sheet (save, Instagram, …); a download in the browser preview. */
export async function shareClip(clipId: string, path: string): Promise<void> {
  if (Platform.OS === "web") {
    Object.assign(document.createElement("a"), { href: apiUrl(path), download: "" }).click();
    return;
  }
  const file = new File(Paths.cache, `forma-short-${clipId}.mp4`);
  if (file.exists) file.delete();
  await File.downloadFileAsync(apiUrl(path), file);
  try {
    await Sharing.shareAsync(file.uri, { mimeType: "video/mp4", UTI: "public.mpeg-4" });
  } finally {
    discard(file.uri);
  }
}
