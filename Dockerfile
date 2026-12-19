FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY app app
RUN pip install --no-cache-dir . && useradd --uid 1000 app
# owner of the data folder on the server
USER app
CMD ["python", "-m", "app.bot"]
