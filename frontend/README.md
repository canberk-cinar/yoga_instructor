# Forma frontend

npm workspaces: `apps/web` (React + Vite), `packages/shared` (API types and client, design tokens, i18n).
Mobile (`apps/mobile`, Expo) follows the web phases. Plan: `../frontend_plan.md` (local only).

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

Design source: the Forma canvas in Claude Design. Tokens live in `packages/shared/src/tokens`; screens use
CSS variables (`--color-*`, `--cat-*`, `--coach-*`), never raw hex values. No red anywhere: warnings are orange,
negative states brown.
