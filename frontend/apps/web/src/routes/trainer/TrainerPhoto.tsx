import { useEffect, useState } from "react";

import { api } from "../../lib/api";

/** The portfolio photo comes from an authenticated endpoint: fetched as a blob. */
export function TrainerPhoto({
  id,
  name,
  hasPhoto,
  size = 96,
  version = 0,
}: {
  id: string;
  name: string;
  hasPhoto: boolean;
  size?: number;
  version?: number;
}) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!hasPhoto) return;
    let made: string | null = null;
    let live = true;
    void api
      .GET("/api/v1/trainers/{trainer_id}/photo", { params: { path: { trainer_id: id } }, parseAs: "blob" })
      .then(({ data }) => {
        if (!live || !(data instanceof Blob)) return;
        made = URL.createObjectURL(data);
        setUrl(made);
      });
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [id, hasPhoto, version]);
  const box = { width: size, height: size, borderRadius: size / 3, flexShrink: 0 } as const;
  return url && hasPhoto ? (
    <img src={url} alt={name} style={{ ...box, objectFit: "cover" }} />
  ) : (
    <span
      role="img"
      aria-label={name}
      style={{
        ...box,
        display: "grid",
        placeItems: "center",
        background: "var(--color-brand-light)",
        color: "var(--color-brand-on-light)",
        fontWeight: 600,
        fontSize: size / 2.6,
      }}
    >
      {name.trim()[0]?.toLocaleUpperCase("tr") ?? "?"}
    </span>
  );
}
