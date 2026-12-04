FROM nginx:alpine

RUN apk add --no-cache iproute2 su-exec \
    && mkdir -p /tmp/nginx/client_body /tmp/nginx/proxy /tmp/nginx/fastcgi /tmp/nginx/uwsgi /tmp/nginx/scgi \
    && chown -R nginx:nginx /tmp/nginx
COPY nginx.conf /etc/nginx/nginx.conf
COPY local-admin-autologin.js /usr/share/nginx/html/local-admin-autologin.js
COPY local-context-selector.js /usr/share/nginx/html/local-context-selector.js
COPY entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh
