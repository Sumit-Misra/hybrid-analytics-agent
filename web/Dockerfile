# The Next.js frontend.
#
# Multi-stage: node_modules and the build toolchain stay in the builder,
# so the runtime image ships only what serving needs.
#
# Runs a production build rather than next dev. Dev mode adds hot reload
# and source maps that are pointless in a container, and this way the
# compose setup exercises the same build path a deployment would.

FROM node:24-slim AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Baked in at build time: NEXT_PUBLIC_ variables are inlined into the
# client bundle, so this cannot be set at runtime.
ARG NEXT_PUBLIC_API_BASE=http://localhost:8000
ENV NEXT_PUBLIC_API_BASE=$NEXT_PUBLIC_API_BASE

RUN npm run build

FROM node:24-slim AS runner

WORKDIR /app
ENV NODE_ENV=production

COPY --from=builder /app/package.json /app/package-lock.json ./
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/next.config.ts ./

RUN npm ci --omit=dev

EXPOSE 3000

CMD ["npm", "start"]
