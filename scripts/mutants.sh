#!/usr/bin/env bash
# Hand-written mutants for ST1 (SPEC §13): each mutant must be killed by the suite.
set -u
cd "$(dirname "$0")/.." || exit 1

run_mutant() {
    local name="$1" file="$2" old="$3" new="$4"
    python3 - "$file" "$old" "$new" <<'PY'
import sys, pathlib
path, old, new = sys.argv[1], sys.argv[2], sys.argv[3]
p = pathlib.Path(path)
text = p.read_text(encoding="utf-8")
if text.count(old) != 1:
    print(f"ANKER FEHLT ({text.count(old)}x): {old[:60]}")
    raise SystemExit(3)
p.write_text(text.replace(old, new), encoding="utf-8")
PY
    if [ $? -ne 0 ]; then
        echo "FEHLER  $name (Anker nicht eindeutig)"
        git checkout -- "$file"
        return
    fi
    if uv run pytest -q >/tmp/mut_$$.log 2>&1; then
        echo "UEBERLEBT  $name"
    else
        echo "GETOETET   $name  ($(grep -cE '^(FAILED|ERROR)' /tmp/mut_$$.log) Tests)"
    fi
    git checkout -- "$file"
    rm -f /tmp/mut_$$.log
}

run_mutant "M1 Freigabe-Kontrolle entfernt" src/skillagent/tools.py \
    'if entry.writes and not self._approved(entry, args):' 'if False and entry.writes:'
run_mutant "M2 Pfadschutz entfernt" src/skillagent/builtin.py \
    'sicher = Path(name).name' 'sicher = name'
run_mutant "M3 Verweisregel aufgeweicht" src/skillagent/wiki.py \
    'if neu and bekannt and not links:' 'if False:'
run_mutant "M4 Schrittgrenze erhoeht" src/skillagent/loop.py \
    'for _schritt in range(self.config.max_turns):' 'for _schritt in range(self.config.max_turns + 1):'
run_mutant "M5 Praezedenz vertauscht" src/skillagent/config.py \
    'layers.extend([layer_toml, layer_env, layer_cli])' 'layers.extend([layer_env, layer_toml, layer_cli])'
run_mutant "M6 Argumentpruefung entfernt" src/skillagent/tools.py \
    'if fehlend:' 'if False:'
run_mutant "M7 Index-Budget ignoriert" src/skillagent/wiki.py \
    'if len(text) <= self.index_budget:' 'if True:'
