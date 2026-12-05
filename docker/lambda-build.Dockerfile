# syntax=docker/dockerfile:1
# Builds the Lambda zip inside the arm64 Lambda base image (06 §3, ADR-03). Used only to build:
# the image is never run, pushed or deployed. `scripts/build_zip.sh` drives it:
#   docker build --target artifact --output type=local,dest=dist/out -f docker/lambda-build.Dockerfile .
# The artifact stage holds exactly one file, sabeel-lambda.zip.
ARG BUILD_PLATFORM=linux/arm64
FROM --platform=${BUILD_PLATFORM} public.ecr.aws/lambda/python:3.14 AS build

COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /bin/uv

ENV UV_PYTHON=/var/lang/bin/python3.14 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /src

# Exactly the `runtime` group, pinned with hashes, wheels only: nothing is compiled or fetched
# unpinned while the zip is built.
COPY pyproject.toml uv.lock .python-version ./
RUN uv export --frozen --no-emit-project --only-group runtime --format requirements-txt \
        --output-file requirements.txt \
 && uv pip install --target /build/package --require-hashes --only-binary :all: --no-deps \
        -r requirements.txt

COPY app /build/package/app
COPY migrations /build/package/migrations

# /var/task is read-only at run time, so bytecode is compiled here, or every cold start compiles it.
# checked-hash pycs depend on the source bytes only (no mtime), so the zip stays reproducible.
RUN python -m compileall -q -j 1 --invalidation-mode checked-hash /build/package

# A reproducible zip: sorted entries, fixed timestamps and modes, so the same inputs give the
# same sha256 (the one artifact promoted staging -> prod, ADR-09). The bytecode is in the zip.
RUN mkdir /dist && python - <<'PY'
import os, zipfile
root = "/build/package"
# uv leaves a top-level bin/ (console scripts of the dependencies) and a .lock file; neither
# belongs in a Lambda package.
skipped = {"bin", ".lock"}
names = sorted(
    os.path.relpath(os.path.join(d, f), root)
    for d, _, files in os.walk(root)
    for f in files
    if os.path.relpath(os.path.join(d, f), root).split(os.sep)[0] not in skipped
)
with zipfile.ZipFile("/dist/sabeel-lambda.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for name in names:
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = (0o755 if os.access(os.path.join(root, name), os.X_OK) else 0o644) << 16
        with open(os.path.join(root, name), "rb") as fh:
            z.writestr(info, fh.read())
PY

FROM scratch AS artifact
COPY --from=build /dist/sabeel-lambda.zip /sabeel-lambda.zip
