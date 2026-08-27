FROM python:3.13-slim

WORKDIR /app

# Dependencies are installed before the source is copied so that editing code
# does not invalidate the pip layer and force a reinstall on every build.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY uwulock/ ./uwulock/

# Unbuffered, or the logs only appear in `docker logs` once the buffer fills,
# which for a quiet bot can be never.
ENV PYTHONUNBUFFERED=1 \
    UWULOCK_STATE=/data/locks.json

# Not root: the bot needs no privileges, and /data is the only thing it writes.
RUN useradd --create-home --uid 10001 uwulock \
 && mkdir -p /data && chown uwulock:uwulock /data
USER uwulock

VOLUME ["/data"]

CMD ["python", "-m", "uwulock"]
