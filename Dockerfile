FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY app app
RUN pip install --no-cache-dir . && useradd --uid 1000 app
# uid 1000 is the server's ubuntu user, who owns the mounted data folder.
USER app
CMD ["python", "-m", "app.bot"]
