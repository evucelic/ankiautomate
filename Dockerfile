# python:3.12-slim, updated by Dependabot
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
WORKDIR /app
COPY requirements-bot.txt .
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements-bot.txt && useradd --uid 1000 app
COPY app/__init__.py app/
COPY app/core app/core
COPY app/bot app/bot
COPY addon/cards.py addon/
# fail the build if a module is missing
RUN python -c "import app.bot.main"
# owner of the data folder on the server
USER app
CMD ["python", "-m", "app.bot.main"]
