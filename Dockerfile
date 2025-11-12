FROM python:3.13-slim

# Install system deps
RUN apt-get update && apt-get install -y \
    git \
    build-essential \
    pkg-config \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Clone the repo (master branch)
RUN git clone https://github.com/djeanql/MidnightMiner.git . && git checkout master

# Install ONLY the required Python deps (no ashmaize-py; uses bundled Rust lib)
RUN pip install --no-cache-dir requests pycardano cbor2 portalocker

# Create logs & wallets dirs
RUN mkdir -p /app/logs /app/wallets

# Copy custom entrypoint
COPY entrypoint.py /app/entrypoint.py

CMD ["python", "entrypoint.py"]