import { ButtonLink } from "../components/Button/Button";
import { Page } from "../components/Page/Page";
import { EmptyState } from "../components/StateScreen/StateScreen";
import { useT } from "../lib/i18n";

/** A screen whose phase has not been built yet (see frontend_plan.md). */
export function Placeholder({ title }: { title: string }) {
  const t = useT();
  return (
    <Page title={title}>
      <EmptyState title={title} body={t.states.soon} />
    </Page>
  );
}

export function NotFound() {
  const t = useT();
  return (
    <Page title={t.states.notFoundTitle}>
      <EmptyState
        title={t.states.notFoundTitle}
        body={t.states.notFoundBody}
        action={<ButtonLink to="/">{t.states.home}</ButtonLink>}
      />
    </Page>
  );
}
