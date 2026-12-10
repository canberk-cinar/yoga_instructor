import { Outlet } from "react-router";

import { ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";

/** Trainer mode is open to approved trainers; everyone else sees where their application stands. */
export function TrainerGate() {
  const t = useT();
  const status = useAuth().me!.trainer;
  if (status.status === "approved") return <Outlet />;
  if (status.status === "pending")
    return (
      <Page title={t.trainer.pendingTitle} heading={null}>
        <Card as="section" aria-labelledby="tg-h" style={{ maxWidth: 640, margin: "0 auto" }}>
          <h1 id="tg-h" style={{ fontSize: 28 }}>
            {t.trainer.pendingTitle}
          </h1>
          <p style={{ margin: 0 }}>{t.trainer.pendingBody}</p>
        </Card>
      </Page>
    );
  const rejected = status.status === "rejected";
  return (
    <Page
      title={t.trainer.kicker}
      heading={
        <Hero
          title={rejected ? t.trainer.rejectedTitle : t.trainer.startTitle}
          lead={rejected ? t.trainer.rejectedBody : t.trainer.startLead}
        />
      }
    >
      {rejected && status.reason && (
        <Card as="section" aria-label={t.trainer.reasonLabel}>
          <strong style={{ fontWeight: 600 }}>{t.trainer.reasonLabel}</strong>
          <p style={{ margin: 0 }}>{status.reason}</p>
        </Card>
      )}
      <div>
        <ButtonLink to="/trainer/apply">{rejected ? t.trainer.reapply : t.trainer.startCta}</ButtonLink>
      </div>
    </Page>
  );
}
