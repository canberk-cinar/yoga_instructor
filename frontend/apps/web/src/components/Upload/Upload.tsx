import s from "./Upload.module.css";

/** A file picker that looks like a secondary button. The real <input type="file"> covers it
 * (transparent), so click, keyboard and screen readers all reach the native control. */
export function Upload({
  label,
  text,
  accept,
  disabled,
  onFile,
}: {
  label: string;
  text: string;
  accept: string;
  disabled?: boolean;
  onFile: (file: File | undefined) => void;
}) {
  return (
    <span className={s.upload} data-disabled={disabled ? "true" : undefined}>
      <span aria-hidden="true">{text}</span>
      <input
        type="file"
        accept={accept}
        aria-label={label}
        disabled={disabled}
        onChange={(e) => {
          onFile(e.target.files?.[0]);
          e.target.value = ""; // the same file can be picked again
        }}
      />
    </span>
  );
}
