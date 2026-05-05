FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY prompts ./prompts
COPY data ./data

RUN pip install --upgrade pip && pip install -e .

RUN mkdir -p /data
ENV REPORTS_DIR=/data/out

EXPOSE 8000
CMD ["uvicorn", "ai_recruiter.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
