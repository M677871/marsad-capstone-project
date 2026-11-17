# syntax=docker/dockerfile:1.7
# Mock SIS admin UI and hosted login (SIS/frontend_sis): a Vite build served by unprivileged nginx.
# Build context: the repository root. Nothing under SIS/ is changed to deploy it.
#
#   docker build -f infra/sis-web/Dockerfile --build-arg VITE_SIS_API_URL=https://sis-api.example -t sis-web .

FROM node:22.13.0-bookworm-slim AS build
WORKDIR /src/SIS/frontend_sis
COPY SIS/frontend_sis/package.json SIS/frontend_sis/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY SIS/frontend_sis/ ./
ARG VITE_SIS_API_URL
RUN test -n "$VITE_SIS_API_URL" || { echo "VITE_SIS_API_URL is required" >&2; exit 1; } \
 && VITE_SIS_API_URL="$VITE_SIS_API_URL" npm run build
# The SIS's own production server block (SIS/frontend_sis/deploy/nginx.conf), with the same two
# hosting changes as the Mrsad UI: port 8080 (unprivileged) and HSTS on (https-only host).
RUN sed -e 's/listen 80;/listen 8080;/' \
        -e 's|# add_header Strict-Transport-Security|add_header Strict-Transport-Security|' \
        deploy/nginx.conf > /tmp/default.conf \
 && grep -q 'listen 8080;' /tmp/default.conf \
 && grep -q '^    add_header Strict-Transport-Security' /tmp/default.conf

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY --from=build /tmp/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/SIS/frontend_sis/dist /usr/share/nginx/html
EXPOSE 8080
