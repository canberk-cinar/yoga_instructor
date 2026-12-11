# Forma frontend

npm workspaces: `apps/web` (React + Vite), `apps/mobile` (Expo + expo-router), `packages/shared` (API types and
client, session, design tokens, i18n). Plan: `../frontend_plan.md` (local only).

React is pinned to one version for web and mobile (root `overrides`): React Native's renderer refuses any other.
Upgrade both together with the Expo SDK (`cd apps/mobile && npx expo install --check`).

```bash
npm install
cp apps/web/.env.example apps/web/.env.local   # VITE_API_URL; the backend's YOGA_CORS_ORIGINS must list http://localhost:5173
npm run dev                                    # http://localhost:5173 (backend: uvicorn main:app --port 8000)
```

| Command                           | What it does                                                                                                         |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `npm run lint` / `npm run format` | eslint + prettier check / fix                                                                                        |
| `npm run typecheck`               | tsc for every workspace                                                                                              |
| `npm test`                        | vitest (shared + web)                                                                                                |
| `npm run e2e`                     | Playwright on the built app: desktop + phone, light + dark, axe                                                      |
| `npm run gen:api`                 | API types from `packages/shared/openapi.json` (export it first: `cd ../backend && python -m scripts.export_openapi`) |
| `npm run gen:tokens`              | `apps/web/src/styles/tokens.css` from the shared design tokens                                                       |

## Mobile

```bash
cd apps/mobile
npx expo start                                      # Expo Go or a dev build; API = this machine's IP, port 8000
EXPO_PUBLIC_API_URL=https://api.example npx expo start
npm test                                            # jest-expo + Testing Library
npm run export:android                              # Metro bundle check (CI runs it too)
```

The refresh token lives in the iOS Keychain / Android Keystore (expo-secure-store) and is sent in the request
body; the browser preview (`npx expo start --web`) keeps it in memory only.

Design source: the Forma canvas in Claude Design. Tokens live in `packages/shared/src/tokens`; screens use
CSS variables (`--color-*`, `--cat-*`, `--coach-*`), never raw hex values. No red anywhere: warnings are orange,
negative states brown.
