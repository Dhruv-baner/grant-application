#!/usr/bin/env sh
# Fails early with a clear message if Python or Node is too old.
py_ok=$(python3 -c 'import sys; print(int(sys.version_info >= (3, 11)))' 2>/dev/null || echo 0)
if [ "$py_ok" != "1" ]; then echo "Python 3.11 or newer is required (found: $(python3 --version 2>&1))."; exit 1; fi
if ! command -v node >/dev/null 2>&1; then echo "Node 20 or newer is required (node not found)."; exit 1; fi
node_major=$(node -p 'process.versions.node.split(".")[0]')
if [ "$node_major" -lt 20 ]; then echo "Node 20 or newer is required (found: $(node --version))."; exit 1; fi
echo "Environment OK: $(python3 --version), node $(node --version)"
