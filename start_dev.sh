#!/bin/sh
# Runs ReliefNet and reloads it when code changes.
exec "$(dirname "$0")/start.sh" --dev "$@"
