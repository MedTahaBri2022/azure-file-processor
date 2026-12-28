FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
RUN useradd -m appuser
USER appuser
# The worker uses the same image with another command.
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
