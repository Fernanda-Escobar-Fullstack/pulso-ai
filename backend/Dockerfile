# Use a supported Python runtime with no development tools.
FROM python:3.11-slim

WORKDIR /app

# Use gosu to prepare the media folder and then drop administrator permissions.
RUN apt-get update \
    && apt-get install --no-install-recommends --yes gosu \
    && rm -rf /var/lib/apt/lists/*

# Install the backend, including the database migration tool.
COPY pyproject.toml ./
COPY src ./src
RUN python -m pip install --no-cache-dir .

# Store the migration files outside the Python package.
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
COPY docker-entrypoint.sh ./docker-entrypoint.sh

# Run the API as a user without administrator permissions.
RUN groupadd --system pulso \
    && useradd --system --gid pulso pulso \
    && mkdir -p /app/data/media \
    && chmod +x /app/docker-entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "pulso.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
