# Optional Fincept Workspace (Xvfb + noVNC) — SCAFFOLD.
#
# This stub stands up a headless X server and a noVNC bridge. Wiring the real
# Fincept-Corporation/FinceptTerminal Qt app (pinned to a v4.x release tag) and
# embedding the noVNC canvas as a Harmony workspace tab is completed in Phase 9.
# It is never on the headless trading pipeline's critical path — see
# docs/fincept-gui.md.
FROM debian:12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        xvfb x11vnc novnc websockify \
    && rm -rf /var/lib/apt/lists/*

ENV DISPLAY=:0 \
    NOVNC_PORT=6080

# Phase 9 replaces this placeholder loop with: launch Fincept under Xvfb, then
# expose it via x11vnc + websockify/noVNC.
CMD ["sh", "-c", "Xvfb :0 -screen 0 1280x800x24 & \
     websockify --web /usr/share/novnc ${NOVNC_PORT} localhost:5900"]
