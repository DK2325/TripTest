# One image for all three services; docker-compose picks the app via `command`.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common ./common
COPY booking_service ./booking_service
COPY wallet_service ./wallet_service
COPY supplier_service ./supplier_service
EXPOSE 8001 8002 8003
