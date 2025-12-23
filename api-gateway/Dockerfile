FROM node:18-alpine

WORKDIR /app

COPY api-gateway/package*.json ./
RUN npm install

COPY api-gateway/ .
COPY proto/ ./proto/

RUN npm run build

CMD ["npm", "start"]
