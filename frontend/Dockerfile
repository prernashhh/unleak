ARG SITE_SOURCE=build
FROM node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f AS nodebase
FROM nodebase AS build
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig*.json vite.config.ts site.html ./
COPY public/ public/
COPY src/ src/
RUN npm run build:site

FROM scratch AS offline
COPY dist-site/ /build/dist-site/
FROM ${SITE_SOURCE} AS bundle
FROM nodebase
# The server needs only the Node binary. Drop unused package managers and apply Alpine security updates.
RUN apk upgrade --no-cache \
    && rm -rf /usr/local/lib/node_modules /opt/yarn* /usr/local/bin/npm /usr/local/bin/npx \
       /usr/local/bin/corepack /usr/local/bin/yarn /usr/local/bin/yarnpkg
WORKDIR /srv
COPY --from=bundle /build/dist-site/ dist-site/
COPY site.mjs ./
ENV SITE_HOST=0.0.0.0
USER node
HEALTHCHECK --interval=30s --timeout=5s CMD ["node","-e","fetch('http://127.0.0.1:8080/').then(r=>process.exit(r.ok?0:1))"]
CMD ["node","site.mjs"]
