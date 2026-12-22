#!/usr/bin/env python3
"""Read-only, exact comparison of CspoE epoch evidence from two providers.

No database, epoch archive, or persistent provider cache is accessed. A failed
fetch or a single differing JSON value is a failed comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def differences(left: Any, right: Any, path: str = "$", limit: int = 20) -> list[str]:
    result: list[str] = []

    def visit(a: Any, b: Any, p: str) -> None:
        if len(result) >= limit:
            return
        if type(a) is not type(b):
            result.append(f"{p}: type {type(a).__name__} != {type(b).__name__}")
        elif isinstance(a, dict):
            for key in sorted(a.keys() | b.keys()):
                if key not in a or key not in b:
                    result.append(f"{p}.{key}: clé absente d'un côté")
                else:
                    visit(a[key], b[key], f"{p}.{key}")
                if len(result) >= limit:
                    break
        elif isinstance(a, list):
            if len(a) != len(b):
                result.append(f"{p}: longueurs {len(a)} != {len(b)}")
            for index, (x, y) in enumerate(zip(a, b)):
                visit(x, y, f"{p}[{index}]")
                if len(result) >= limit:
                    break
        elif a != b:
            result.append(f"{p}: valeurs différentes")

    visit(left, right, path)
    return result


def fetch(base: str, key: str, pool: str, epoch: int,
          previous_delegators: list[str], previous_owners: list[str]) -> dict[str, Any]:
    from core.blockfrost import BlockfrostClient

    client = BlockfrostClient(
        project_id=key, pool_id=pool, base_url=base, cache_dir=None,
    )
    return client.closed_epoch_evidence(
        epoch, epoch + 1, pool,
        previous_delegators=previous_delegators,
        previous_owners=previous_owners,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--left-json", type=Path, help="preuve de référence hors ligne")
    parser.add_argument("--right-json", type=Path, help="preuve candidate hors ligne")
    parser.add_argument("--epoch", type=int, help="époque close à interroger en direct")
    parser.add_argument("--pool-id", help="pool bech32 à interroger en direct")
    parser.add_argument("--previous-delegators-json", type=Path, help="liste ordonnée des délégants N-1")
    parser.add_argument("--previous-owners-json", type=Path, help="liste ordonnée des propriétaires N-1")
    args = parser.parse_args()
    offline = args.left_json is not None or args.right_json is not None
    if offline:
        if args.left_json is None or args.right_json is None:
            parser.error("fournir les deux fichiers JSON")
        left = json.loads(args.left_json.read_text(encoding="utf-8"))
        right = json.loads(args.right_json.read_text(encoding="utf-8"))
    else:
        if args.epoch is None or not args.pool_id or args.epoch < 0:
            parser.error("fournir --epoch et --pool-id, ou deux fichiers JSON")
        # Never pass credentials as CLI arguments or include them in the report.
        left_key = os.environ.get("CSPOE_PARITY_REFERENCE_KEY")
        right_key = os.environ.get("CSPOE_PARITY_CANDIDATE_KEY")
        if not left_key or not right_key:
            parser.error("définir CSPOE_PARITY_REFERENCE_KEY et CSPOE_PARITY_CANDIDATE_KEY")
        def addresses(file: Path | None) -> list[str]:
            value = json.loads(file.read_text(encoding="utf-8")) if file else []
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                parser.error("les listes de délégants/propriétaires doivent être des tableaux de chaînes")
            return value
        previous_delegators = addresses(args.previous_delegators_json)
        previous_owners = addresses(args.previous_owners_json)
        try:
            left = fetch("https://cardano-mainnet.blockfrost.io/api/v0", left_key,
                         args.pool_id, args.epoch, previous_delegators, previous_owners)
            right = fetch("https://cardano-mainnet.blockfrost-m1.dmtr.host/api/v0", right_key,
                          args.pool_id, args.epoch, previous_delegators, previous_owners)
        except Exception as exc:
            print(json.dumps({"ok": False, "stage": "fetch", "error_type": type(exc).__name__}, indent=2))
            return 2
    left_bytes, right_bytes = canonical(left), canonical(right)
    diff = differences(left, right)
    report = {
        "ok": not diff and left_bytes == right_bytes,
        "mode": "offline" if offline else "live",
        "comparison": "exact JSON, including array order, values, field presence and types",
        "reference_sha256": hashlib.sha256(left_bytes).hexdigest(),
        "candidate_sha256": hashlib.sha256(right_bytes).hexdigest(),
        "first_differences": diff,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
