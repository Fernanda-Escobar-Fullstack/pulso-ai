#!/bin/sh
set -eu

# Give the application access to mounted media storage.
chown -R pulso:pulso /app/data/media

# Run the requested command without administrator permissions.
exec gosu pulso "$@"
