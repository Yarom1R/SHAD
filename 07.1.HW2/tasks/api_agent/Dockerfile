FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install .

COPY api_agent/ ./api_agent/

CMD ["python", "-m", "api_agent.app"]