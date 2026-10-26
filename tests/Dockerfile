FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    pytest==8.4.1 \
    pytest-json-ctrf==0.3.5 \
    numpy==2.4.4 \
    scipy==1.17.1

# Unprivileged account used to run all agent-authored code (the
# repaired /app/lotplan package). Grading logic itself runs as root,
# but the agent's code is only ever invoked as this user, in a
# subprocess, so a poisoned solver.py cannot touch anything the root
# grading process owns (see tests/test_hidden.py and tests/test.sh).
RUN useradd --create-home --shell /usr/sbin/nologin --uid 10001 solver

COPY . /tests/
RUN mkdir -p /app

WORKDIR /tests
