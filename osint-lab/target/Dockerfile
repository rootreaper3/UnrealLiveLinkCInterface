# Builds the fictional "Acme Logistics" target: several name-based vhosts
# served by nginx, all generated at build time from generate.py.
FROM python:3.12-alpine AS build
WORKDIR /build
COPY generate.py .
RUN mkdir -p ../challenges && python3 generate.py /build/site

FROM nginx:1.27-alpine
COPY --from=build /build/site /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s CMD wget -qO- --header "Host: www.acmelogistics.lab" http://127.0.0.1/robots.txt >/dev/null || exit 1
