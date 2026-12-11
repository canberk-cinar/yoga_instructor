import { Placeholder } from "../../src/components/Placeholder";
import { useT } from "../../src/lib/auth";

export default function Screen() {
  const t = useT();
  return <Placeholder title={t.mobile.portfolio} />;
}
