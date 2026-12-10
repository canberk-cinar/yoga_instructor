import { QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { createBrowserRouter, type RouteObject, RouterProvider } from "react-router";

import { AppShell } from "./components/Page/Page";
import { ToastProvider } from "./components/Toast/Toast";
import { makeQueryClient } from "./lib/api";
import { I18nProvider } from "./lib/i18n";
import { Coaches } from "./routes/Coaches";
import { DesignSystem } from "./routes/DesignSystem";
import { NotFound, Placeholder } from "./routes/Placeholder";

/** Screens not built yet show a placeholder; each phase in frontend_plan.md replaces its own. */
const soon = (path: string, title: string): RouteObject => ({ path, element: <Placeholder title={title} /> });

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Placeholder title="Bugün" /> },
      { path: "coaches", element: <Coaches /> },
      { path: "design-system", element: <DesignSystem /> },
      soon("program", "Program"),
      soon("progress", "İlerleme"),
      soon("explore", "Keşfet"),
      soon("live", "Canlı ders"),
      soon("premium", "Premium"),
      soon("notifications", "Bildirimler"),
      soon("settings", "Profil ve ayarlar"),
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
          <RouterProvider router={router} />
        </ToastProvider>
      </QueryClientProvider>
    </I18nProvider>
  );
}
