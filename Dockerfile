# Deploy anywhere that runs a container (Railway, Fly.io, Cloud Run, …).
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8000 RAPPORT_DB=default-tenant RAPPORT_SUB=alex RAPPORT_MODEL=rule
EXPOSE 8000
# HYDRA_DB_API_KEY (and ANTHROPIC_API_KEY if using Claude) are provided at runtime.
# serve.py reads $PORT itself, so no shell expansion is needed.
CMD ["python", "serve.py"]
