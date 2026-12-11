FROM node:24-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build
# vite preview serves the build and uses the /api proxy from vite.config.ts
CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "5173"]
