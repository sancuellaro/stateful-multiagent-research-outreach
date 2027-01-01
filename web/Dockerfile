# syntax=docker/dockerfile:1

FROM node:22-bookworm-slim AS dev

WORKDIR /app

COPY package.json ./
RUN npm install && chown -R node:node /app

USER node

COPY --chown=node:node . .

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "-H", "0.0.0.0", "-p", "3000"]