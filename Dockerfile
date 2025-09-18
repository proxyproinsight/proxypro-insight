FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python packages with retry logic
RUN pip install --no-cache-dir --retries 3 --timeout 60 -r requirements.txt

# Copy application code
COPY . .

# Create data directory
RUN mkdir -p data

VOLUME ["/app/data"]
CMD ["python", "mass_validator.py"]
