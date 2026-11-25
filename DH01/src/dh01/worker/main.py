"""Punto de entrada del worker.

Se ejecuta como proceso aparte de C-API, igual que en la vista V-DEP:

    python -m dh01.worker.main --once
    python -m dh01.worker.main --interval 10
"""

from __future__ import annotations

import argparse
import time

from dh01.interfaces.http.dependencies import build_container
from dh01.worker.outbox_dispatcher import dispatch_pending, refresh_sis_cache


def run_once(container) -> None:
    report = dispatch_pending(container)
    sis = refresh_sis_cache(container)
    print(
        f"outbox: reclamadas={report.claimed} enviadas={report.delivered} "
        f"reintento={report.retried} retenidas={report.exhausted} | "
        f"sis: {sis}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Worker de DH-01")
    parser.add_argument("--once", action="store_true", help="un solo ciclo")
    parser.add_argument("--interval", type=int, default=10, help="segundos entre ciclos")
    args = parser.parse_args()

    container = build_container()
    from dh01.infrastructure.db.seed import seed_if_empty

    seed_if_empty(container)

    if args.once:
        run_once(container)
        return

    print(f"Worker activo. Ciclo cada {args.interval}s. Ctrl+C para detener.")
    while True:
        run_once(container)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
