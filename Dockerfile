FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web/ .
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py plan.py test_prism.py evaluate.py benchmark.py cache_bench.py ./
COPY --from=ui /ui/dist ./web/dist
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
