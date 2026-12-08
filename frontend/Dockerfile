FROM node:22-bookworm-slim AS builder
WORKDIR /srv
COPY frontend/ ./
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=$BACKEND_URL NEXT_TELEMETRY_DISABLED=1 COMPLIANCEIQ_STANDALONE=1
RUN --mount=type=secret,id=build_ca,target=/tmp/build-ca.crt \
    if [ -s /tmp/build-ca.crt ]; then export NODE_EXTRA_CA_CERTS=/tmp/build-ca.crt; fi \
    && npm ci --no-audit --no-fund \
    && npm run build \
    && mkdir -p .next/standalone/.next \
    && cp -R .next/static .next/standalone/.next/static \
    && if [ -d public ]; then cp -R public .next/standalone/public; fi \
    && rm -rf node_modules /root/.npm .next/cache

FROM node:22-bookworm-slim
WORKDIR /srv
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0
COPY --from=builder --chown=node:node /srv/.next/standalone ./
USER node
EXPOSE 3000
CMD ["node", "server.js"]
