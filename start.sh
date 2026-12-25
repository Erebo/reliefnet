#!/bin/sh
# Sets up and runs ReliefNet on Linux or macOS. Options are in scripts/start.py.
set -eu
cd "$(dirname "$0")"

# In Git Bash on Windows, start.bat does the work.
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*) exec cmd //c start.bat "$@" ;;
esac

UV_VERSION=0.14.0
RELIEFNET_UV="$PWD/.tools/uv-$UV_VERSION/uv"
# uv finds the computer's own Python, and only downloads one if there is none to use.
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python" UV_PYTHON_PREFERENCE=system UV_NO_CONFIG=1
unset VIRTUAL_ENV PYTHONHOME PYTHONPATH

if command -v uv >/dev/null 2>&1 && uv pip install --help 2>/dev/null | grep -q -- --torch-backend; then
  RELIEFNET_UV="$(command -v uv)"
elif [ ! -x "$RELIEFNET_UV" ]; then
  echo "Getting ready. The first run can take a few minutes."
  mkdir -p .tools
  if command -v curl >/dev/null 2>&1; then
    curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" -o .tools/install-uv.sh
  elif command -v wget >/dev/null 2>&1; then
    wget -qO .tools/install-uv.sh "https://astral.sh/uv/$UV_VERSION/install.sh"
  else
    echo "Please install curl first, then run this again." >&2
    exit 1
  fi
  UV_INSTALL_DIR="$(dirname "$RELIEFNET_UV")" UV_NO_MODIFY_PATH=1 sh .tools/install-uv.sh --quiet
  rm .tools/install-uv.sh
fi

export RELIEFNET_UV
exec "$RELIEFNET_UV" run --quiet --no-project --python ">=3.12,<3.15" scripts/start.py "$@"
