FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 app
COPY --chown=app:app graphsim ./graphsim
COPY --chown=app:app web ./web
USER app
EXPOSE 8000
CMD ["uvicorn","graphsim.api:create_app","--factory","--host","0.0.0.0","--port","8000"]
