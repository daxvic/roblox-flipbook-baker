#!/usr/bin/env bash
# Bake every set in a palette file: bash bake_all.sh <palette name> [bake options...]
#   Reads palettes/<name>.json, writes out/<name>/. Extra options go to every bake, e.g. --suffix _v2
# A set's prefix picks its effect: pop* -> pop, coin* -> coin_shine, sparkle* -> sparkle_loop (as a loop),
# hit* -> hit_star, gem* -> gem_burst (pixel art). Prints one BAKE_OK/BAKE_FAIL line per sheet; exits 1 if any failed.
# Set PYTHON to use another Python, such as a virtual environment's.
set -uo pipefail
cd "$(dirname "$0")"
name="${1:?usage: bash bake_all.sh <palette name> [bake options...]}"
shift
python="${PYTHON:-python}"
palette="palettes/$name.json"
[ -f "$palette" ] || { echo "no palette $palette"; exit 1; }
sets="$("$python" -c "import json,sys; print(' '.join(k for k in json.load(open(sys.argv[1])) if not k.startswith('_')))" "$palette")" || exit 1
fail=0
for set in ${sets//$'\r'/}; do
  case "$set" in
    pop*) source=shaders/pop.glsl; options=() ;;
    coin*) source=shaders/coin_shine.glsl; options=() ;;
    sparkle*) source=shaders/sparkle_loop.glsl; options=(--loop) ;;
    hit*) source=shaders/hit_star.glsl; options=() ;;
    gem*) source=scenes/gem_burst.js; options=(--pixel 64 --upscale 4) ;;
    *) echo "BAKE_FAIL $set: no effect for this prefix"; fail=1; continue ;;
  esac
  "$python" bake_flipbook.py "$source" "out/$name" --palette "$palette" --set "$set" ${options[@]+"${options[@]}"} "$@" || fail=1
done
exit $fail
