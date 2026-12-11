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
import { LoadingState } from "./components/StateScreen/StateScreen";
import { NotFound, Placeholder } from "./routes/Placeholder";
import { RouteError } from "./routes/RouteError";
import { TrainerGate } from "./routes/trainer/TrainerGate";
import { Today } from "./routes/Today";

/** Screens not built yet show a placeholder; each phase in frontend_plan.md replaces its own. */
// Route-level code splitting: each screen group loads on first visit (sign-in and Today stay in the main bundle).
const Chat = lazy(() => import("./routes/chat/Chat").then((m) => ({ default: m.Chat })));
const Studio = lazy(() => import("./routes/studio/Studio").then((m) => ({ default: m.Studio })));
const Assistant = lazy(() => import("./routes/studio/Assistant").then((m) => ({ default: m.Assistant })));
const Library = lazy(() => import("./routes/studio/Library").then((m) => ({ default: m.Library })));
const LessonDetail = lazy(() => import("./routes/studio/Library").then((m) => ({ default: m.LessonDetail })));
const ShortsConsents = lazy(() =>
  import("./routes/consents/ShortsConsents").then((m) => ({ default: m.ShortsConsents })),
);
const Coaches = lazy(() => import("./routes/Coaches").then((m) => ({ default: m.Coaches })));
const DesignSystem = lazy(() => import("./routes/DesignSystem").then((m) => ({ default: m.DesignSystem })));
const Onboarding = lazy(() =>
  import("./routes/onboarding/Onboarding").then((m) => ({ default: m.Onboarding })),
);
const Settings = lazy(() => import("./routes/settings/Settings").then((m) => ({ default: m.Settings })));
const Inbox = lazy(() => import("./routes/inbox/Inbox").then((m) => ({ default: m.Inbox })));
const FakeCheckout = lazy(() => import("./routes/pay/PayPages").then((m) => ({ default: m.FakeCheckout })));
const PayResult = lazy(() => import("./routes/pay/PayPages").then((m) => ({ default: m.PayResult })));
const Receipt = lazy(() => import("./routes/pay/PayPages").then((m) => ({ default: m.Receipt })));
const Groups = lazy(() => import("./routes/live/Groups").then((m) => ({ default: m.Groups })));
const Live = lazy(() => import("./routes/live/Live").then((m) => ({ default: m.Live })));
const Book = lazy(() => import("./routes/booking/Book").then((m) => ({ default: m.Book })));
const Bookings = lazy(() => import("./routes/booking/Bookings").then((m) => ({ default: m.Bookings })));
const TrainerHome = lazy(() =>
  import("./routes/booking/TrainerHome").then((m) => ({ default: m.TrainerHome })),
);
const AdminAccounts = lazy(() =>
  import("./routes/admin/AdminPanel").then((m) => ({ default: m.AdminAccounts })),
);
const AdminFeatures = lazy(() =>
  import("./routes/admin/AdminPanel").then((m) => ({ default: m.AdminFeatures })),
);
const AdminOverview = lazy(() =>
  import("./routes/admin/AdminPanel").then((m) => ({ default: m.AdminOverview })),
);
const AdminRoles = lazy(() => import("./routes/admin/AdminPanel").then((m) => ({ default: m.AdminRoles })));
const AdminShell = lazy(() => import("./routes/admin/AdminPanel").then((m) => ({ default: m.AdminShell })));
const TrainerApplications = lazy(() =>
  import("./routes/admin/TrainerApplications").then((m) => ({ default: m.TrainerApplications })),
);
const Apply = lazy(() => import("./routes/trainer/Apply").then((m) => ({ default: m.Apply })));
const Explore = lazy(() => import("./routes/trainer/Explore").then((m) => ({ default: m.Explore })));
const Income = lazy(() => import("./routes/trainer/Income").then((m) => ({ default: m.Income })));
const Portfolio = lazy(() => import("./routes/trainer/Portfolio").then((m) => ({ default: m.Portfolio })));
const ProfileEdit = lazy(() =>
  import("./routes/trainer/ProfileEdit").then((m) => ({ default: m.ProfileEdit })),
);
const Premium = lazy(() => import("./routes/premium/Premium").then((m) => ({ default: m.Premium })));
const Progress = lazy(() => import("./routes/progress/Progress").then((m) => ({ default: m.Progress })));
const Equipment = lazy(() => import("./routes/training/Equipment").then((m) => ({ default: m.Equipment })));
const Program = lazy(() => import("./routes/training/Program").then((m) => ({ default: m.Program })));
const ProgramEdit = lazy(() =>
  import("./routes/training/ProgramEdit").then((m) => ({ default: m.ProgramEdit })),
);
const Workout = lazy(() => import("./routes/training/Workout").then((m) => ({ default: m.Workout })));
const WorkoutDone = lazy(() =>
  import("./routes/training/WorkoutDone").then((m) => ({ default: m.WorkoutDone })),
);

const Room = lazy(() => import("./routes/live/Room"));

const soon = (path: string, title: string): RouteObject => ({ path, element: <Placeholder title={title} /> });

const pub = (path: string, element: JSX.Element): RouteObject => ({
  path,
  element: <PublicOnly>{element}</PublicOnly>,
});

const routeTable: RouteObject[] = [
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
      { path: "consents/shorts", element: <ShortsConsents /> },
      { path: "trainer/apply", element: <Apply /> },
      {
        path: "trainer",
        element: <TrainerGate />,
        children: [
          { index: true, element: <TrainerHome /> },
          { path: "groups", element: <Groups /> },
          { path: "profile", element: <ProfileEdit /> },
          { path: "assistant", element: <Assistant /> },
          { path: "studio", element: <Studio /> },
          { path: "library", element: <Library /> },
          { path: "library/:lessonId", element: <LessonDetail /> },
          soon("students", "Öğrencilerim"),
          { path: "income", element: <Income /> },
          { path: "inbox", element: <Inbox /> },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];

/** Every screen gets the friendly error state: inside the app shell (the menu stays) and at the top. */
const suspended = (el: RouteObject["element"]) =>
  el ? <Suspense fallback={<LoadingState />}>{el}</Suspense> : el;

const withError = (r: RouteObject, depth = 0): RouteObject =>
  r.index || !r.children || depth > 0
    ? ({ ...r, element: suspended(r.element), errorElement: <RouteError /> } as RouteObject)
    : {
        ...r,
        element: suspended(r.element),
        errorElement: <RouteError />,
        children: r.children.map((c) => withError(c, depth + 1)),
      };

export const routes: RouteObject[] = routeTable.map((r) => withError(r));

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
