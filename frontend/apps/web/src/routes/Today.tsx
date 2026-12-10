import { ButtonLink } from "../components/Button/Button";
import { Page } from "../components/Page/Page";
import { EmptyState } from "../components/StateScreen/StateScreen";
import { useAuth } from "../lib/auth";
import { useT } from "../lib/i18n";

/** Placeholder for the "Bugün" screen until W3 (program and workout). */
export function Today() {
  const t = useT();
  const { me } = useAuth();
  const name = me?.user.display_name?.split(" ")[0];
  return (
    <Page
      title={t.nav.today}
      heading={
        <h1 style={{ fontSize: 40, letterSpacing: "-0.03em" }}>{name ? `Merhaba ${name}` : t.nav.today}</h1>
      }
    >
      <EmptyState
        title={t.nav.today}
        body={t.states.soon}
        action={<ButtonLink to="/coaches">{t.nav.coach}</ButtonLink>}
      />
    </Page>
  );
}
