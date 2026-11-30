# A stand-in for somebody else's API (see main.py). Pinned base image, no root.
FROM python:3.13.3-slim-bookworm@sha256:56a11364ffe0fee3bd60af6d6d5209eba8a99c2c16dc4c7c5861dc06261503cc

RUN pip install --no-cache-dir fastapi==0.165.0 "uvicorn==0.55.0" \
    && useradd --create-home --uid 10001 service

WORKDIR /srv
COPY main.py .
USER service

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
