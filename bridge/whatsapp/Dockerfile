FROM node:22-slim

WORKDIR /app
ENV NODE_ENV=production BRIDGE_HOST=0.0.0.0 SESSION_DIR=/data/session

COPY package.json package-lock.json ./
COPY index.js messages.js server.js ./
RUN npm ci --omit=dev && mkdir /data && chown node:node /data
USER node

VOLUME /data
CMD ["node", "index.js"]
