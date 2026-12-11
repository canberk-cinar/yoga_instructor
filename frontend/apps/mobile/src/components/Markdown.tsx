import { Text as RNText, StyleSheet, View } from "react-native";

import { useTheme } from "../theme";
import { Text } from "./Text";

/**
 * The small Markdown subset the coach replies use (same as the web): paragraphs, "- " lists,
 * **bold** and [n] citation markers. Rendered as Text elements only, so model output cannot inject markup.
 */
export function Markdown({ text, color }: { text: string; color?: string }) {
  const blocks: Array<{ kind: "p" | "li"; lines: string[] }> = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const last = blocks.at(-1);
    if (line.startsWith("- ")) blocks.push({ kind: "li", lines: [line.slice(2)] });
    else if (!line) blocks.push({ kind: "p", lines: [] });
    else if (last?.kind === "p" && last.lines.length) last.lines.push(line);
    else blocks.push({ kind: "p", lines: [line] });
  }
  return (
    <View style={styles.gap}>
      {blocks
        .filter((b) => b.lines.length)
        .map((b, i) =>
          b.kind === "li" ? (
            <View key={i} style={styles.li}>
              <Text color={color}>•</Text>
              <Text color={color} style={styles.fill}>
                <Inline text={b.lines[0]!} />
              </Text>
            </View>
          ) : (
            <Text key={i} color={color}>
              {b.lines.map((l, j) => (
                <Text key={j} color={color}>
                  {j > 0 ? "\n" : ""}
                  <Inline text={l} />
                </Text>
              ))}
            </Text>
          ),
        )}
    </View>
  );
}

function Inline({ text }: { text: string }) {
  const { c } = useTheme();
  return (
    <>
      {text.split(/(\*\*[^*]+\*\*|\[\d+\])/g).map((part, i) => {
        if (/^\*\*[^*]+\*\*$/.test(part))
          return (
            // A bare nested Text keeps the parent's colour and size; only the weight changes.
            <RNText key={i} style={styles.bold}>
              {part.slice(2, -2)}
            </RNText>
          );
        if (/^\[\d+\]$/.test(part))
          return (
            <Text key={i} variant="small" color={c.brandText}>
              {part}
            </Text>
          );
        return part;
      })}
    </>
  );
}

const styles = StyleSheet.create({
  gap: { gap: 8 },
  li: { flexDirection: "row", gap: 8 },
  fill: { flex: 1 },
  bold: { fontFamily: "Inter_600SemiBold" },
});
