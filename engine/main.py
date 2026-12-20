#!/usr/bin/env python3
"""Motor de Super Mouse Gestures: punto de entrada.

Hoy (cortes AN1-AN2) `--list` y `--probe`. El bucle de captura llega en el corte A1. Los mensajes
de diagnóstico van en inglés (regla de la skill de plugins: logs sin traducir); lo que
ve el usuario lo pinta el plugin QML desde i18n/.
"""

import argparse
import json
import os
import select
import sys
import time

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


def cmd_probe(seconds: float, include_test: bool) -> int:
    """Lee SIN tomar (sin EVIOCGRAB) todos los ratones unos segundos y dice cuál se movió.
    El ratón sigue funcionando normal mientras tanto: solo se escucha."""
    mice = [d for d in devices.physical_mice(include_test) if devices.readable(d)]
    fds = {}
    for d in mice:
        try:
            fds[os.open(d.path, os.O_RDONLY | os.O_NONBLOCK)] = d
        except OSError:
            continue
    counts = {fd: 0 for fd in fds}
    end = time.monotonic() + seconds
    try:
        while (left := end - time.monotonic()) > 0:
            ready, _, _ = select.select(list(fds), [], [], left)
            for fd in ready:
                try:
                    data = os.read(fd, devices.EVENT_SIZE * 64)
                except BlockingIOError:
                    continue
                counts[fd] += sum(1 for t, c, _ in devices.unpack_events(data)
                                  if t == devices.EV_REL and c in (devices.REL_X, devices.REL_Y))
    finally:
        for fd in fds:
            os.close(fd)
    rows = sorted(({"name": fds[fd].name, "event": fds[fd].event, "phys": fds[fd].phys,
                    "moves": n} for fd, n in counts.items()), key=lambda r: -r["moves"])
    pick = rows[0] if rows and rows[0]["moves"] > 0 else None
    print(json.dumps({"pick": pick, "all": rows}))
    return 0 if pick else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="super-mouse-gestures-engine")
    parser.add_argument("--list", action="store_true", help="list physical mice (no grab)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--probe", type=float, metavar="SECONDS", nargs="?", const=5.0,
                        help="listen (no grab) and report which mouse moved")
    parser.add_argument("--include-test", action="store_true", help="also consider the test mouse")
    args = parser.parse_args(argv)
    if args.list:
        return cmd_list(args.json)
    if args.probe is not None:
        return cmd_probe(args.probe, args.include_test)
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
