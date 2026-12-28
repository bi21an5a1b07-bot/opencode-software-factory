# Coding standards: Docker

## Checks and commands
- hadolint <Dockerfile>
- Pin base images by digest (FROM image:tag@sha256:...). Removing a pin is blocked.
- Optional, FACTORY_SCAN=1: trivy config (it downloads its check data). Version 4.4: grype runs in the security layer of factory-checks.

## Safety
- Agents never run docker push or docker login.
- Dockerfiles, .dockerignore, and compose files may be edited when the task asks for them.

- Run containers as a non-root USER.
- Pin all base images by digest (FROM image:tag@sha256:...). Removing an existing digest pin or adding a new FROM line without @sha256:... (other than FROM scratch or a prior multi-stage alias) is blocked.
