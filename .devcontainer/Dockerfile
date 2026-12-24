# See here for image contents: https://github.com/devcontainers/images/blob/main/src/python/.devcontainer/Dockerfile
# See here for proposed version of container: https://github.com/devcontainers/templates/blob/main/src/python/devcontainer-template.json

# [Choice] Python version (use -bookworm or -bullseye variants on local arm64/Apple Silicon): 3, 3.13, 3.14, 3.15, 3.16, 3-bookworm, 3.13-bookworm, 3.14-bookworm, 3.15-bookworm, 3.16-bookworm, 3-bullseye, 3.13-bullseye, 3.14-bullseye, 3.15-bullseye, 3.16-bullseye
ARG VARIANT=3-trixie
FROM mcr.microsoft.com/devcontainers/python:3-${VARIANT}

RUN pip install --upgrade pip

# Install uv
ENV PATH="/root/.local/bin/:$PATH"
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# RUN curl -LsSf https://astral.sh/uv/install.sh | sh
RUN echo 'eval "$(uv generate-shell-completion bash)"' >> ~/.bashrc \
    && echo 'eval "$(uvx --generate-shell-completion bash)"' >> ~/.bashrc
