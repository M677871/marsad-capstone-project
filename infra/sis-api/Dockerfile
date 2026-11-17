# syntax=docker/dockerfile:1.7
# Mock SIS API (SIS/backend_sis): Node 22 + Express + Prisma. Build context: the repository root.
# Nothing under SIS/ is changed to deploy it, and SIS/backend_sis/keys/ is never copied (the root
# .dockerignore excludes it): the production RS256 key pair comes from Railway variables, written
# to a private temporary file at start by entrypoint.sh.
#
#   docker build -f infra/sis-api/Dockerfile -t sis-api .

FROM node:22.13.0-bookworm-slim
ENV NODE_ENV=production PORT=4000
WORKDIR /app
# `npm ci` keeps devDependencies on purpose: `prisma` (the CLI) is one, and it is needed both by
# the postinstall `prisma generate` and by the pre-deploy `prisma migrate deploy`.
COPY SIS/backend_sis/package.json SIS/backend_sis/package-lock.json SIS/backend_sis/prisma.config.js ./
COPY SIS/backend_sis/src/prisma ./src/prisma
RUN npm ci --include=dev --no-audit --no-fund && npm cache clean --force
COPY SIS/backend_sis/src ./src
COPY SIS/backend_sis/public ./public
COPY SIS/backend_sis/scripts ./scripts
COPY --chmod=0755 infra/sis-api/entrypoint.sh /usr/local/bin/sis-entrypoint
RUN chown -R root:root /app && test ! -e /app/keys
USER node
EXPOSE 4000
ENTRYPOINT ["/usr/local/bin/sis-entrypoint"]
CMD ["node", "src/server.js"]
