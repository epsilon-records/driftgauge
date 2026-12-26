FROM docker.io/library/node:24-bookworm-slim AS build
WORKDIR /app
COPY package.json package-lock.json .npmrc ./
RUN npm ci
COPY . .
# Public address of the Epsilon ID (Clerk) instance; leave empty for the keyless demo.
ARG DRIFTGAUGE_CLERK_FRONTEND_API=""
ENV DRIFTGAUGE_CLERK_FRONTEND_API=$DRIFTGAUGE_CLERK_FRONTEND_API
RUN npm run build

FROM docker.io/nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/build /usr/share/nginx/html
EXPOSE 8080
