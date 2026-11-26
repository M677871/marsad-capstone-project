# syntax=docker/dockerfile:1.7
FROM node:22.13.0-bookworm-slim AS build
WORKDIR /src/marsad/frontend
COPY marsad/frontend/package.json marsad/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY marsad/frontend/ ./
COPY marsad/public /src/marsad/public
ARG VITE_MRSAD_API_URL
RUN test -n "$VITE_MRSAD_API_URL" || { echo "VITE_MRSAD_API_URL is required" >&2; exit 1; } \
 && VITE_MRSAD_API_URL="$VITE_MRSAD_API_URL" npm run build
RUN sed -e 's/listen 80;/listen 8080;/' \
        -e 's|# add_header Strict-Transport-Security|add_header Strict-Transport-Security|' \
        nginx.conf > /tmp/default.conf \
 && grep -q 'listen 8080;' /tmp/default.conf \
 && grep -q '^    add_header Strict-Transport-Security' /tmp/default.conf

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY --from=build /tmp/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/marsad/frontend/dist /usr/share/nginx/html
EXPOSE 8080
