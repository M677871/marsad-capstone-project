# syntax=docker/dockerfile:1.7
FROM node:22.13.0-bookworm-slim
ENV NODE_ENV=production PORT=4000
WORKDIR /app
COPY SIS/backend_sis/package.json SIS/backend_sis/package-lock.json SIS/backend_sis/prisma.config.js ./
COPY SIS/backend_sis/src/prisma ./src/prisma
RUN npm ci --include=dev --no-audit --no-fund && npm cache clean --force
COPY SIS/backend_sis/src ./src
COPY SIS/backend_sis/public ./public
COPY SIS/backend_sis/scripts ./scripts
COPY --chmod=0755 marsad/infra/docker/sis-api/entrypoint.sh /usr/local/bin/sis-entrypoint
RUN chown -R root:root /app && test ! -e /app/keys
USER node
EXPOSE 4000
ENTRYPOINT ["/usr/local/bin/sis-entrypoint"]
CMD ["node", "src/server.js"]
