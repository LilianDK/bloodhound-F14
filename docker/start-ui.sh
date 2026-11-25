#!/bin/sh
# Start the Streamlit UI. Seeds sample data on first start unless SEED_DEMO=0.
set -e
if [ "${SEED_DEMO:-1}" = "1" ] && [ ! -f data/meetings.json ]; then
    bloodhound-f14-demo
fi
exec bloodhound-f14-ui --server.address 0.0.0.0 --server.port 8501 --server.headless true
