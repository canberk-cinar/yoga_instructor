import { QueryClientProvider } from "@tanstack/react-query";
import { type JSX, lazy, Suspense, useState } from "react";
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
import { LoadingState } from "./components/StateScreen/StateScreen";
import { NotFound, Placeholder } from "./routes/Placeholder";
import { Settings } from "./routes/settings/Settings";
import { Inbox } from "./routes/inbox/Inbox";
import { FakeCheckout, PayResult, Receipt } from "./routes/pay/PayPages";
import { Groups } from "./routes/live/Groups";
import { Live } from "./routes/live/Live";
import { Book } from "./routes/booking/Book";
import { Bookings } from "./routes/booking/Bookings";
import { TrainerHome } from "./routes/booking/TrainerHome";
import {
  AdminAccounts,
  AdminFeatures,
  AdminOverview,
  AdminRoles,
  AdminShell,
} from "./routes/admin/AdminPanel";
import { TrainerApplications } from "./routes/admin/TrainerApplications";
import { Apply } from "./routes/trainer/Apply";
import { Explore } from "./routes/trainer/Explore";
import { Income } from "./routes/trainer/Income";
import { Portfolio } from "./routes/trainer/Portfolio";
import { ProfileEdit } from "./routes/trainer/ProfileEdit";
import { TrainerGate } from "./routes/trainer/TrainerGate";
import { Premium } from "./routes/premium/Premium";
import { Progress } from "./routes/progress/Progress";
import { Today } from "./routes/Today";
import { Equipment } from "./routes/training/Equipment";
import { Program } from "./routes/training/Program";
import { ProgramEdit } from "./routes/training/ProgramEdit";
import { Workout } from "./routes/training/Workout";
import { WorkoutDone } from "./routes/training/WorkoutDone";

/** Screens not built yet show a placeholder; each phase in frontend_plan.md replaces its own. */
const Room = lazy(() => import("./routes/live/Room"));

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
    path: "admin",
    element: (
      <RequireAccount>
        <AdminShell />
      </RequireAccount>
    ),
    children: [
      { index: true, element: <AdminOverview /> },
      { path: "features", element: <AdminFeatures /> },
      { path: "accounts", element: <AdminAccounts /> },
      { path: "roles", element: <AdminRoles /> },
      { path: "trainer-applications", element: <TrainerApplications /> },
    ],
  },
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
      { path: "explore", element: <Explore /> },
      { path: "trainers/:trainerId", element: <Portfolio /> },
      { path: "trainers/:trainerId/book", element: <Book /> },
      { path: "bookings", element: <Bookings /> },
      { path: "pay/result/:orderId", element: <PayResult /> },
      { path: "pay/fake/:token", element: <FakeCheckout /> },
      { path: "pay/receipt/:orderId", element: <Receipt /> },
      { path: "live", element: <Live /> },
      {
        path: "room/:kind/:id",
        element: (
          <Suspense fallback={<LoadingState />}>
            <Room />
          </Suspense>
        ),
      },
      { path: "premium", element: <Premium /> },
      { path: "notifications", element: <Inbox /> },
      { path: "trainer/apply", element: <Apply /> },
      {
        path: "trainer",
        element: <TrainerGate />,
        children: [
          { index: true, element: <TrainerHome /> },
          { path: "groups", element: <Groups /> },
          { path: "profile", element: <ProfileEdit /> },
          soon("assistant", "Ders asistanı"),
          soon("studio", "Stüdyo"),
          soon("library", "Hazır dersler"),
          soon("students", "Öğrencilerim"),
          { path: "income", element: <Income /> },
          { path: "inbox", element: <Inbox /> },
        ],
      },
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
