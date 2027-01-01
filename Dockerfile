# python:3.12-slim, updated by Dependabot
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /app
COPY requirements-bot.txt .
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements-bot.txt && useradd --uid 1000 app
COPY app/__init__.py app/
COPY app/core app/core
COPY app/bot app/bot
# fail the build if a module is missing
RUN python -c "import app.bot.main"
# owner of the data folder on the server
USER app
CMD ["python", "-m", "app.bot.main"]
