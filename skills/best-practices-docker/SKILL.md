---
name: best-practices-docker
description: "Docker best practices, container patterns, and anti-patterns. Use when you write, verify, or review Dockerfiles or Compose files."
---

# Best practices: Docker

## Idiomatic best practices
- Use multi-stage builds, so the final image holds only runtime files. Copy build output with `COPY --from=<stage>`.
- Start from a small, trusted base image, such as an official or verified publisher image.
- Pin base images by digest (`name:tag@sha256:...`). Refresh pins with a dependency update tool.
- Add a `.dockerignore` file to keep unneeded files out of the build context.
- Order instructions so that rarely changed layers come first and the build cache is reused.
- Include only needed runtime packages, use `--no-install-recommends`, and remove package lists in the same `RUN`.
- Prefer `COPY` to `ADD` for local files. Use `ADD` for remote files only with a checksum.
- Run as a non-root `USER` with an explicit user identifier when the service allows it. Do not add `sudo`.
- Use an absolute `WORKDIR` instead of `RUN cd ... &&`.
- Set `ENTRYPOINT` to the main command and `CMD` to its default flags.
- Add a `HEALTHCHECK` when the platform uses it.
- Do not put secrets in `ARG` or `ENV`. Use build secrets (`RUN --mount=type=secret`).
- Keep one concern per container.
- Keep containers ephemeral: no required state inside the container file system.
- Start the Dockerfile with `# syntax=docker/dockerfile:1`.

## Appropriate structural patterns
- Builder stage plus slim runtime stage.
- Compose `extends` to reuse a common service definition. It does not work with `docker stack deploy`.
- Compose secrets as files under `/run/secrets/<name>`, granted per service.
- Declare `VOLUME` for data that must persist, and `EXPOSE` for the usual port.

## Pattern anti-patterns to avoid
- No `latest` or other moving tag as the only pin.
- No secrets baked into image layers, build arguments, or environment variables.
- No root user when a non-root user works.
- No `ADD` where `COPY` is enough.
- No unrelated applications in one container.
- No relative `WORKDIR`.
