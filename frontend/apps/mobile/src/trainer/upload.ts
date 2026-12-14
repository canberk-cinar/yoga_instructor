/**
 * Trainer files. Pickers copy what was chosen into the app's cache; identity documents must not stay
 * there, so the copy is deleted after the upload.
 */
import { unwrap } from "@forma/shared/api";
import * as DocumentPicker from "expo-document-picker";
import { File } from "expo-file-system";
import { Platform } from "react-native";

import { api } from "../lib/api";
import { type PhotoSource, pickPhoto } from "../lib/photos";

export interface Local {
  uri: string;
  name: string;
}

/** A PDF or an image from the phone's files; null when the picker was closed. */
export async function pickDocument(): Promise<Local | null> {
  const result = await DocumentPicker.getDocumentAsync({
    type: ["application/pdf", "image/jpeg", "image/png"],
    copyToCacheDirectory: true,
  });
  const asset = result.canceled ? undefined : result.assets[0];
  return asset ? { uri: asset.uri, name: asset.name } : null;
}

export async function pickImage(source: PhotoSource): Promise<Local | "denied" | null> {
  const picked = await pickPhoto(source);
  return picked === "denied" || !picked ? picked : { uri: picked.uri, name: "photo.jpg" };
}

async function formWith(file: Local): Promise<FormData> {
  const form = new FormData();
  if (Platform.OS === "web") form.append("file", await (await fetch(file.uri)).blob(), file.name);
  else form.append("file", new File(file.uri) as unknown as Blob);
  return form;
}

function discard(uri: string) {
  if (Platform.OS === "web") return;
  try {
    new File(uri).delete();
  } catch {
    // The system clears its cache anyway.
  }
}

// The boundary is set by fetch itself (the client defaults to JSON).
const multipart = {
  bodySerializer: (b: unknown) => b as FormData,
  headers: { "Content-Type": null },
} as const;

export async function uploadDocument(
  file: Local,
  kind: "id_front" | "id_back" | "certificate",
  title: string,
) {
  try {
    const form = await formWith(file);
    form.append("kind", kind);
    form.append("title", title.slice(0, 120));
    return await unwrap(
      api.POST("/api/v1/trainer/application/documents", { body: form as never, ...multipart }),
    );
  } finally {
    discard(file.uri);
  }
}

export async function uploadPortfolioPhoto(file: Local) {
  try {
    const form = await formWith(file);
    return await unwrap(api.PUT("/api/v1/trainer/profile/photo", { body: form as never, ...multipart }));
  } finally {
    discard(file.uri);
  }
}
