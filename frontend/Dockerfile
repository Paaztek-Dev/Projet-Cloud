# syntax=docker/dockerfile:1
# --- Étape 1 : compilation de la SPA ---
FROM node:22-alpine AS build
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# --- Étape 2 : fichiers statiques servis par nginx non root ---
FROM nginxinc/nginx-unprivileged:1.31-alpine
LABEL org.opencontainers.image.title="pcb-inspect-frontend"
# Correctifs de sécurité des paquets Alpine (relevés par Trivy), puis retour à l'utilisateur non root
USER root
RUN apk upgrade --no-cache
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /build/dist /usr/share/nginx/html
EXPOSE 8080
