FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src src
RUN pip install --no-cache-dir .
USER nobody
CMD ["uvicorn", "cod_exception_lab.api:app", "--host", "0.0.0.0", "--port", "8000"]
