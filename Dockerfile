# Builder stage: static UI (same-origin, so VITE_API_URL stays empty).
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/mina/package.json frontend/mina/package-lock.json ./
RUN npm ci
COPY frontend/mina/ ./
RUN VITE_API_URL="" VITE_JARVIS_TOKEN="" npm run build

# Runtime stage: FastAPI serves the API and the built UI on $PORT.
FROM python:3.11-slim AS app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/backend
COPY backend/requirements-server.txt ./
RUN pip install --no-cache-dir -r requirements-server.txt
COPY backend/ ./
COPY --from=web /web/dist ./web
ENV PORT=8080
EXPOSE 8080
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
