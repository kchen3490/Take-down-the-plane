FROM eclipse-temurin:21-jdk

ENV DEBIAN_FRONTEND=noninteractive
ENV DISPLAY=:99

RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb \
    x11vnc \
    novnc \
    websockify \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY RPGproject/src /app/src
COPY Resources /app/Resources

RUN mkdir -p /app/out && javac -d /app/out /app/src/*.java

RUN printf '<!DOCTYPE html><html><head><meta http-equiv="refresh" content="0;url=vnc.html?autoconnect=1&resize=scale"></head><body></body></html>\n' > /usr/share/novnc/index.html

EXPOSE 8080

CMD ["sh", "-c", "Xvfb :99 -screen 0 1920x1080x24 & sleep 1 && x11vnc -display :99 -nopw -listen localhost -xkb -forever -shared -noxdamage -wait 20 -defer 20 & (sleep 3 && websockify --web=/usr/share/novnc/ 8080 localhost:5900) & exec java -XX:InitialRAMPercentage=50.0 -XX:MaxRAMPercentage=80.0 -cp /app/out RPG"]
