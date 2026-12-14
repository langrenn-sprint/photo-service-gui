FROM python:3.13-slim

RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*
# Install the same pinned uv version used by CI.
COPY --from=ghcr.io/astral-sh/uv:0.11.19 /uv /uvx /bin/

# Copy the application into the container.
COPY . /app

# Install the application dependencies.
WORKDIR /app
RUN uv sync --frozen --no-dev

# Expose the application port.
EXPOSE 8080

# Run the application.
CMD ["/app/.venv/bin/gunicorn", "photo_service_gui:create_app",  "--config=photo_service_gui/gunicorn_config.py", "--worker-class", "aiohttp.GunicornWebWorker"]
