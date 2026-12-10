import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";

import { ToastProvider } from "../components/Toast/Toast";
import { AuthProvider } from "../lib/auth";
import { I18nProvider } from "../lib/i18n";
import { routes } from "../App";

/** Renders the real route table at `path`, with fresh query cache and providers. */
export function renderRoute(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return render(
    <I18nProvider>
      <QueryClientProvider client={client}>
        <ToastProvider>
          <AuthProvider>
            <RouterProvider router={router} />
          </AuthProvider>
        </ToastProvider>
      </QueryClientProvider>
    </I18nProvider>,
  );
}

export function renderUi(ui: ReactElement) {
  return render(<I18nProvider>{ui}</I18nProvider>);
}
