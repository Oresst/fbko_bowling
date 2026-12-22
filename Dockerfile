FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY manage.py .
COPY apps/ apps/
COPY config/ config/
COPY templates/ templates/
COPY static/ static/

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
