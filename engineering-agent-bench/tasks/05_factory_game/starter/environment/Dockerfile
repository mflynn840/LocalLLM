FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /workspace
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        chromium=156.0.8078.129-1~deb12u1 \
        fonts-liberation=1:1.07.4-11 \
    && rm -rf /var/lib/apt/lists/*
ENV CHROME_BIN=/usr/bin/chromium PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
