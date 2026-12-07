FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY shiplog ./shiplog
RUN pip install --no-cache-dir .

COPY fixtures ./fixtures
COPY eval ./eval

EXPOSE 8000
CMD ["uvicorn", "shiplog.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
