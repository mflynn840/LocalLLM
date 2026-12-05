ARG GAME_BASE_IMAGE=node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb
FROM ${GAME_BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive
ENV CHROME_BIN=/usr/bin/chromium
ENV PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        chromium=156.0.8078.129-1~deb12u1 \
        fonts-liberation=1:1.07.4-11 \
        util-linux=2.38.1-5+deb12u3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

COPY package.json package-lock.json /opt/engbench-browser/

RUN npm ci --prefix /opt/engbench-browser --omit=dev --ignore-scripts \
    && npm cache clean --force

CMD ["node", "--version"]
