FROM nginx:1.31.10-alpine3.24
COPY default.conf /etc/nginx/conf.d/default.conf
CMD ["nginx", "-g", "daemon off; pid /tmp/nginx.pid;"]
