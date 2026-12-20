#!/usr/bin/env python3
"""Motor de Super Mouse Gestures: punto de entrada.

Hoy (corte AN1) solo `--list`. El bucle de captura llega en el corte A1. Los mensajes
de diagnóstico van en inglés (regla de la skill de plugins: logs sin traducir); lo que
ve el usuario lo pinta el plugin QML desde i18n/.
"""

import argparse
import json
import sys

import devices


def cmd_list(as_json: bool) -> int:
    mice = devices.physical_mice()
    rows = [{"name": d.name, "event": d.event, "phys": d.phys, "readable": devices.readable(d)}
            for d in mice]
    if as_json:
        print(json.dumps(rows))
    else:
        for r in rows:
            print(f"{r['event']:<9} {r['name']:<40} {r['phys']}{'' if r['readable'] else '  (no access)'}")
    return 0 if rows else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="super-mouse-gestures-engine")
    parser.add_argument("--list", action="store_true", help="list physical mice (no grab)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    if args.list:
        return cmd_list(args.json)
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
