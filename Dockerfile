# python:3.12-slim at a fixed digest; Dependabot proposes newer ones.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
WORKDIR /app
COPY requirements-bot.txt .
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements-bot.txt && useradd --uid 1000 app
COPY app/__init__.py app/
COPY app/core app/core
COPY app/bot app/bot
COPY addon/cards.py addon/
# The build fails on a bot that cannot start for want of a module.
RUN python -c "import app.bot.main"
# uid 1000 is the server's ubuntu user, who owns the mounted data folder.
USER app
CMD ["python", "-m", "app.bot.main"]
