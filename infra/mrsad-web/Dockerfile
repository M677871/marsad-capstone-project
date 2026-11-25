# syntax=docker/dockerfile:1.7
# Mrsad dashboard (marsad/frontend): a Vite build served by unprivileged nginx.
# Build context: the repository root.
#
#   docker build -f infra/mrsad-web/Dockerfile --build-arg VITE_MRSAD_API_URL=https://api.example -t mrsad-web .
#
# VITE_MRSAD_API_URL is fixed at build time (Vite inlines it), so it is a required build argument;
# Railway passes the service variable of the same name.

FROM node:22.13.0-bookworm-slim AS build
WORKDIR /src/marsad/frontend
COPY marsad/frontend/package.json marsad/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY marsad/frontend/ ./
# vite.config.js serves static assets (the Mrsad logo) from ../public
COPY marsad/public /src/marsad/public
ARG VITE_MRSAD_API_URL
RUN test -n "$VITE_MRSAD_API_URL" || { echo "VITE_MRSAD_API_URL is required" >&2; exit 1; } \
 && VITE_MRSAD_API_URL="$VITE_MRSAD_API_URL" npm run build
# The team's production server block (marsad/frontend/nginx.conf, verified in Phase 10), with two
# hosting changes: port 8080 (an unprivileged process cannot bind 80) and HSTS switched on, which
# that file says to do once the site is https-only (Railway serves only https).
RUN sed -e 's/listen 80;/listen 8080;/' \
        -e 's|# add_header Strict-Transport-Security|add_header Strict-Transport-Security|' \
        nginx.conf > /tmp/default.conf \
 && grep -q 'listen 8080;' /tmp/default.conf \
 && grep -q '^    add_header Strict-Transport-Security' /tmp/default.conf

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY --from=build /tmp/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/marsad/frontend/dist /usr/share/nginx/html
EXPOSE 8080
