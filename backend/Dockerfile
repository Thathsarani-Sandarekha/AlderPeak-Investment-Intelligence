FROM python:3.11-slim
WORKDIR /project
COPY backend/requirements.txt /project/backend/requirements.txt
RUN pip install --no-cache-dir -r /project/backend/requirements.txt
COPY backend/app /project/backend/app
COPY backend/alembic.ini /project/backend/alembic.ini
COPY backend/migrations /project/backend/migrations
COPY data /project/data
COPY evals/results /project/evals/results
ENV PYTHONPATH=/project/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
