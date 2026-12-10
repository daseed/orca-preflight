#!/usr/bin/env bash
# Construit le wheel et l'installe dans le dossier de plugins d'OrcaSlicer (macOS). Redémarrer Orca ensuite.
set -euo pipefail
cd "$(dirname "$0")/.."

PLUGINS="${ORCA_PLUGINS_DIR:-$HOME/Library/Application Support/OrcaSlicer/orca_plugins}"
DEST="$PLUGINS/orca-preflight"
SPIKE="$PLUGINS/preflight_spike"

rm -rf dist
uv run --python 3.12 --with build python -m build --wheel --outdir dist
WHL=$(ls dist/*.whl)
echo "Wheel : $WHL"

mkdir -p "$DEST"
find "$DEST" -maxdepth 1 -name '*.whl' -delete     # Orca refuse un dossier contenant plusieurs .whl
# Orca 2.5.3 n'extrait le wheel que si __whl_extracted__ est absent (PythonInterpreter.cpp) :
# sans ça, il garde l'ancien code à version égale.
rm -rf "$DEST/__whl_extracted__"
cp "$WHL" "$DEST/"
echo "Installé dans : $DEST"

if [ -d "$SPIKE" ]; then
  read -r -p "Supprimer le plugin de test « preflight_spike » ($SPIKE) ? [o/N] " ans || ans=""
  if [[ "$ans" =~ ^[oOyY]$ ]]; then
    rm -rf "$SPIKE"
    echo "Spike supprimé."
  fi
fi
echo "Redémarrez OrcaSlicer."
