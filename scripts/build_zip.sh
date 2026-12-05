#!/usr/bin/env bash
# Build the Lambda zip in the arm64 Lambda base image and write its sha256 (06 §3, ADR-09).
#
#   scripts/build_zip.sh            -> dist/sabeel-lambda.zip and dist/sabeel-lambda.zip.sha256
#
# The only artifact that may be deployed is the arm64 one. On an x86 machine without QEMU the build
# cannot run; the script then stops. To exercise the *recipe* anyway, set ALLOW_NON_ARM64=1 and
# BUILD_PLATFORM=linux/amd64: the output is named ...-UNOFFICIAL-<arch>.zip and must never be uploaded.
set -euo pipefail
cd "$(dirname "$0")/.."

platform="${BUILD_PLATFORM:-linux/arm64}"
out_dir="${OUT_DIR:-dist}"
# Lambda limit: 250 MB unzipped, including layers. Warn early, fail at the limit.
limit_mb=250
warn_mb=200

arch="${platform#linux/}"
zip_name="sabeel-lambda.zip"
if [[ "$platform" != "linux/arm64" ]]; then
  [[ "${ALLOW_NON_ARM64:-0}" == "1" ]] || {
    echo "build_zip.sh: the deployable zip is arm64 (ADR-01); BUILD_PLATFORM=$platform needs ALLOW_NON_ARM64=1" >&2
    exit 2
  }
  zip_name="sabeel-lambda-UNOFFICIAL-${arch}.zip"
  echo "build_zip.sh: WARNING: $platform build for local checks only: do not deploy $zip_name" >&2
elif [[ "$(uname -m)" != "aarch64" && "$(uname -m)" != "arm64" ]]; then
  # An arm64 container on an x86 host needs QEMU user emulation (binfmt).
  if ! docker run --rm --platform linux/arm64 public.ecr.aws/docker/library/alpine:3 true >/dev/null 2>&1; then
    echo "build_zip.sh: this machine cannot run arm64 containers (no QEMU/binfmt). Build on an arm64 runner," >&2
    echo "or install emulation: docker run --privileged --rm tonistiigi/binfmt --install arm64" >&2
    exit 2
  fi
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$out_dir"

docker build \
  --file docker/lambda-build.Dockerfile \
  --build-arg "BUILD_PLATFORM=$platform" \
  --target artifact \
  --output "type=local,dest=$work" \
  .

cp "$work/sabeel-lambda.zip" "$out_dir/$zip_name"
(cd "$out_dir" && sha256sum "$zip_name" >"$zip_name.sha256")

python3 - "$out_dir/$zip_name" "$limit_mb" "$warn_mb" <<'PY'
import os
import sys
import zipfile

path, limit_mb, warn_mb = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
with zipfile.ZipFile(path) as z:
    names = z.namelist()
    unzipped = sum(i.file_size for i in z.infolist())
for required in (
    "app/entrypoints/api.py",
    "app/entrypoints/auth_triggers.py",
    "fastapi/__init__.py",
    "mangum/__init__.py",
):
    if required not in names:
        sys.exit(f"build_zip.sh: {required} is missing from the zip")
for forbidden in ("tests/", "scripts/", "docs/", ".env"):
    if any(n.startswith(forbidden) for n in names):
        sys.exit(f"build_zip.sh: {forbidden} must not be in the zip")
mb = unzipped / 1024 / 1024
zipped_mb = os.path.getsize(path) / 1024 / 1024
print(f"zip: {len(names)} files, {mb:.1f} MB unzipped, {zipped_mb:.1f} MB zipped")
if mb > limit_mb:
    sys.exit(f"build_zip.sh: {mb:.0f} MB unzipped exceeds the Lambda limit of {limit_mb} MB")
if mb > warn_mb:
    print(f"build_zip.sh: WARNING: {mb:.0f} MB unzipped is close to the {limit_mb} MB limit", file=sys.stderr)
PY
cat "$out_dir/$zip_name.sha256"
