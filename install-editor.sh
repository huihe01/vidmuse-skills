#!/bin/sh
set -eu

# Install only the editing suite from this checkout.
root=$(CDPATH= cd "$(dirname "$0")" && pwd)
exec npx --yes skills add "$root" --skill vidmuse-editor vidmuse-auth vidmuse-asr vidmuse-generate-audio vidmuse-video-effects -g -y "$@"
