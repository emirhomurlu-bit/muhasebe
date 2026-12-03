FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
ENV TZ=Europe/Istanbul PANEL_DATA=/data PORT=8080
WORKDIR /app
COPY . .
VOLUME /data
EXPOSE 8080
CMD ["python", "server.py"]
