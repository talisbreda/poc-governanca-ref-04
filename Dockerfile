FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY sql ./sql
COPY dados ./dados
COPY scripts ./scripts
COPY tests ./tests
RUN pip install --no-cache-dir -e ".[teste]"
ENV REF04_SQL_DIR=/app/sql
EXPOSE 8000
