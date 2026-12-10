import { QueryClientProvider } from "@tanstack/react-query";
import { type JSX, useState } from "react";
import { createBrowserRouter, type RouteObject, RouterProvider } from "react-router";

import { AppShell } from "./components/Page/Page";
import { AuthProvider } from "./lib/auth";
import { PublicOnly, RequireAccount, RequireStep } from "./lib/guards";
import { ToastProvider } from "./components/Toast/Toast";
import { makeQueryClient } from "./lib/api";
import { I18nProvider } from "./lib/i18n";
import { Login } from "./routes/auth/Login";
import { ForgotPassword, ResetPassword } from "./routes/auth/Password";
import { Signup } from "./routes/auth/Signup";
import { VerifyEmail } from "./routes/auth/VerifyEmail";
import { Chat } from "./routes/chat/Chat";
import { Coaches } from "./routes/Coaches";
import { DesignSystem } from "./routes/DesignSystem";
import { Onboarding } from "./routes/onboarding/Onboarding";
import { NotFound, Placeholder } from "./routes/Placeholder";
import { Settings } from "./routes/settings/Settings";
import { Inbox } from "./routes/inbox/Inbox";
import { Premium } from "./routes/premium/Premium";
import { Progress } from "./routes/progress/Progress";
import { Today } from "./routes/Today";
import { Equipment } from "./routes/training/Equipment";
import { Program } from "./routes/training/Program";
import { ProgramEdit } from "./routes/training/ProgramEdit";
import { Workout } from "./routes/training/Workout";
import { WorkoutDone } from "./routes/training/WorkoutDone";

/** Screens not built yet show a placeholder; each phase in frontend_plan.md replaces its own. */
const soon = (path: string, title: string): RouteObject => ({ path, element: <Placeholder title={title} /> });

const pub = (path: string, element: JSX.Element): RouteObject => ({
  path,
  element: <PublicOnly>{element}</PublicOnly>,
});

export const routes: RouteObject[] = [
  pub("login", <Login />),
  pub("signup", <Signup />),
  pub("forgot-password", <ForgotPassword />),
  { path: "reset-password", element: <ResetPassword /> }, // works signed in or out
  {
    path: "verify-email",
    element: (
      <RequireStep step="/verify-email">
        <VerifyEmail />
      </RequireStep>
    ),
  },
  {
    path: "onboarding",
    element: (
      <RequireStep step="/onboarding">
        <Onboarding />
      </RequireStep>
    ),
  },
  { path: "design-system", element: <AppShell />, children: [{ index: true, element: <DesignSystem /> }] },
  {
    element: (
      <RequireAccount>
        <AppShell />
      </RequireAccount>
    ),
    children: [
      { index: true, element: <Today /> },
      { path: "settings", element: <Settings /> },
      { path: "settings/:section", element: <Settings /> },
      { path: "coaches", element: <Coaches /> },
      { path: "chat", element: <Chat /> },
      { path: "program", element: <Program /> },
      { path: "program/edit", element: <ProgramEdit /> },
      { path: "program/equipment", element: <Equipment /> },
      { path: "workout/:sessionId", element: <Workout /> },
      { path: "workouts/:logId", element: <WorkoutDone /> },
      { path: "progress", element: <Progress /> },
      soon("explore", "Keşfet"),
      soon("live", "Canlı ders"),
      { path: "premium", element: <Premium /> },
      { path: "notifications", element: <Inbox /> },
      soon("trainer", "Takvim"),
      soon("trainer/groups", "Grup dersleri"),
      soon("trainer/profile", "Profilim"),
      soon("trainer/assistant", "Ders asistanı"),
      soon("trainer/studio", "Stüdyo"),
      soon("trainer/library", "Hazır dersler"),
      soon("trainer/students", "Öğrencilerim"),
      soon("trainer/income", "Kazanç"),
      soon("trainer/inbox", "Bildirimler ve mesajlar"),
      { path: "*", element: <NotFound /> },
    ],
  },
];

export function App() {
  const [queryClient] = useState(makeQueryClient);
  const [router] = useState(() => createBrowserRouter(routes));
  return (
    <I18nProvider>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <AuthProvider>
            <RouterProvider router={router} />
          </AuthProvider>
        </ToastProvider>
      </QueryClientProvider>
    </I18nProvider>
  );
}
