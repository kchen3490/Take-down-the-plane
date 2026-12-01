FROM eclipse-temurin:21-jdk

ENV DEBIAN_FRONTEND=noninteractive
ENV MAX_SESSIONS=2
ENV GAME_JAVA_OPTS="-Xms256m -Xmx1536m"

RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb \
    x11vnc \
    novnc \
    python3-aiohttp \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY RPGproject/src /app/src
COPY Resources /app/Resources
COPY session_server.py /app/session_server.py

RUN mkdir -p /app/out && javac -d /app/out /app/src/*.java

RUN printf '<!DOCTYPE html><html><head><meta http-equiv="refresh" content="0;url=vnc.html?autoconnect=1&resize=scale"></head><body></body></html>\n' > /usr/share/novnc/index.html

EXPOSE 8080

CMD ["python3", "/app/session_server.py"]
