FROM node:22-alpine AS swagger_assets
WORKDIR /assets
# Pin the UI distribution; no lifecycle scripts, CDN, or Node runtime in Flask.
RUN npm pack --ignore-scripts swagger-ui-dist@5.34.1 && tar -xzf swagger-ui-dist-5.34.1.tgz

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip==26.2 \
    && python -m pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=swagger_assets /assets/package /opt/swagger-ui
EXPOSE 5000
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "app:create_app()"]
