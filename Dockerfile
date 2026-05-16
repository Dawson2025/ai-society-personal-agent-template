# Personal Agent — minimal containerized deployment.
# Build:
#   docker build -t personal-agent .
# Run (mounts your context dir read-only and reads .env from the host):
#   docker run --rm --env-file .env \
#       -v /absolute/path/to/your/context:/context:ro \
#       -e CONTEXT_DIR=/context \
#       personal-agent

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY personal_agent.py ./

# Run as a non-root user — your token + context never need root.
RUN useradd --create-home --uid 10001 agent
USER agent

ENTRYPOINT ["python", "/app/personal_agent.py"]
