FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY blackout_checker/ ./blackout_checker/
ENTRYPOINT ["python", "-m", "blackout_checker"]
CMD ["--config", "/config.json", "--state", "/data/monitor.db"]
