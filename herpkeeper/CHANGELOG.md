# Changelog

## 0.0.2

- The add-on now ships the application itself: a FastAPI service on the ingress
  port with a health endpoint and the panel shell.
- Pinned the base image to `python:3.12-slim-bookworm` directly in the
  Dockerfile. The Supervisor replaced the base image declared in `build.yaml`
  with its own Alpine base, where `apt-get` does not exist, so the image failed
  to build.
- Removed `build.yaml`. The base image is no longer overridable from outside the
  Dockerfile, which keeps the local, CI and Home Assistant builds identical.

## 0.0.1

- Repository skeleton: add-on configuration, option translations (en, cs), documentation. The application itself is not included yet.
