#!/bin/bash
# Run a command that can see its own attempt and not the answers: the Windows drives, the home directory and /tmp are
# empty for it, apart from the attempt's directory, the tests' Python and the program itself. The network stays open.
# Why: on 2026-12-16 a model that was started in the wrong directory searched the disk, found the fixes and used them.
# This keeps a model from coming across them. It is not a sandbox against one that wants to get out.
# Usage: hide.sh <attempt directory> <program> [argument...]; starts in <attempt directory>/app. Needs util-linux 2.39.
export HIDE_RUN=$1 HIDE_DATA=${NOBENCH_DATA:-$HOME/.local/share/nobench}/venv HIDE_PROGRAM=$(dirname "$(readlink -f "$2")")
shift
exec unshare --map-current-user --keep-caps --mount bash -c '
  set -e
  mount -t tmpfs none /tmp
  for d in "$HIDE_RUN" "$HIDE_DATA" "$HIDE_PROGRAM"; do mkdir -p "/tmp/keep$d"; mount --bind "$d" "/tmp/keep$d"; done
  for drive in /mnt/?; do if [ -d "$drive" ]; then mount -t tmpfs none "$drive"; fi; done
  mount -t tmpfs none "$HOME"
  for d in "$HIDE_RUN" "$HIDE_DATA" "$HIDE_PROGRAM"; do mkdir -p "$d"; mount --bind "/tmp/keep$d" "$d"; umount "/tmp/keep$d"; done
  rm -d /tmp/keep 2>/dev/null || true
  cd "$HIDE_RUN/app"
  unset HIDE_DATA HIDE_PROGRAM HIDE_RUN
  exec setpriv --inh-caps=-all --ambient-caps=-all "$@"' hide "$@"
