FROM python:3.9-slim

WORKDIR /app

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application
COPY . .

# Run uvicorn on port 8080 (or process.env.PORT)
CMD ["uvicorn", "bot:app", "--host", "0.0.0.0", "--port", "8080"]
