FROM python:3.13.17-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -r -u 10001 app
COPY contractscope ./contractscope
COPY sql ./sql
USER app
CMD ["python", "-m", "uvicorn", "contractscope.api:app", "--host", "0.0.0.0", "--port", "8000"]
