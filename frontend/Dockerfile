# Forma web app: built once, served by nginx, which also proxies /api to the backend
# (same origin: the refresh cookie is SameSite=Strict and CORS is not needed).
FROM node:26-slim AS build
WORKDIR /src
COPY package.json package-lock.json tsconfig.base.json ./
COPY packages/shared/package.json packages/shared/
COPY apps/web/package.json apps/web/
COPY apps/mobile/package.json apps/mobile/
RUN npm ci --workspace @forma/web --workspace @forma/shared --include-workspace-root
COPY packages packages
COPY apps/web apps/web
# Empty = same origin.
ARG VITE_API_URL=""
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build -w @forma/web

FROM nginx:1.29-alpine
COPY deploy-nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/apps/web/dist /usr/share/nginx/html
EXPOSE 80
