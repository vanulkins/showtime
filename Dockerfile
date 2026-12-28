FROM python:3.12-slim-bookworm
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /showtime
COPY requirements.txt requirements-ui.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-ui.txt
COPY assets/showtime assets/showtime
COPY assets/tap assets/tap
COPY assets/inter assets/inter
COPY scripts scripts
COPY examples examples
COPY tests tests
COPY profiles profiles
COPY docs docs
COPY SKILL.md README.md ./
CMD ["python", "scripts/showtime_doctor.py"]
