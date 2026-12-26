FROM python:3.14-slim

LABEL maintainer="alexandre.abadie@inria.fr"

# The docker client starts the jobs in their own containers
RUN apt-get update && \
    apt-get install -y --no-install-recommends docker-cli && \
    apt-get clean && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

WORKDIR /var/lib/murdock

# The editable mode keeps a single copy of the code, the one that
# docker-compose.yml replaces with the code of the host
COPY pyproject.toml README.md LICENSE murdock.py ./
COPY murdock ./murdock
RUN python3 -m pip install --no-cache-dir -e .[systemd]

ARG UID=1000
ARG GID=1000

RUN groupadd --gid ${GID} murdock
RUN useradd --home-dir /var/lib/murdock --shell /bin/bash --uid ${UID} --gid ${GID} murdock
USER murdock

EXPOSE 8000

ENTRYPOINT ["./murdock.py"]
