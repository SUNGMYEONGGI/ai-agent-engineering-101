"""Read-only owner context for the single Dec 12 incident. Never authorizes a payment."""
import hashlib
import json
import re
from dataclasses import dataclass


REQUEST = "tmp/hermes-pending-review-1212.json"
RELEASE = "tmp/hermes-reviewed-buy-1212.json"
INCIDENT = 1797066365.399955
SOY = "G53c53244"
FIELDS = {"ts", "credits", "to", "data_hex", "state", "quote", "sku", "qty"}


@dataclass(frozen=True)
class Review:
    phase: str  # off (ordinary rules), hold (invalid), review (diagnose only), released
    allowed: frozenset = frozenset()

    def preview(self, rows):
        if self.phase == "off":
            return rows
        if self.phase != "released":
            return []
        # The controller verified codes. A label can only disqualify, never authorize.
        # "우유/두유" is a shared category, not a product name.
        def excluded(row):
            name = "".join(str(row.get(k, "")) for k in ("name", "item", "product_name"))
            return re.search("두유|베지밀|콩국물|그린비아|soya?milk", "".join(name.lower().split()))

        blocked = {r.get("sku") for r in rows if excluded(r)}
        return [r for r in rows if r.get("sku") in self.allowed and r["sku"] not in blocked]


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def _read(path):
    if path.is_symlink():
        raise ValueError("unexpected link")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)


def _verified(record, now):
    return (isinstance(record, dict)
            and set(record) == {"row_sha256", "verified_at", "chain_id", "chain_through", "ledger_through",
                                "soy_stock", "no_matching_transfer", "no_matching_supply"}
            and all(type(record[k]) is int for k in ("verified_at", "chain_id", "chain_through",
                                                     "ledger_through", "soy_stock"))
            and INCIDENT < record["verified_at"] <= now
            and record["chain_id"] == 450815 and record["chain_through"] >= 25638495
            and record["ledger_through"] >= 153236 and record["soy_stock"] == 0
            and record["no_matching_transfer"] is True and record["no_matching_supply"] is True
            and re.fullmatch("[0-9a-f]{64}", record["row_sha256"]))


def _matches(rows, digest):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return False
    # Leave old non-supply rows alone. Any other unresolved supply blocks review.
    unresolved = [r for r in rows if "quote" in r and (r.get("state") != "confirmed" or not r.get("tx_hash"))]
    if len(unresolved) != 1:
        return False
    row = unresolved[0]
    return (set(row) == FIELDS and row["state"] == "pending" and row["ts"] == INCIDENT
            and row["sku"] == SOY and type(row["qty"]) is int and row["qty"] == 1
            and type(row["credits"]) is int and row["credits"] == 4208
            and isinstance(row["quote"], str) and row["quote"].strip()
            and re.fullmatch("0x[0-9a-fA-F]{40}", row["to"])
            and row["data_hex"] == "0x" + hashlib.sha256(row["quote"].encode()).hexdigest()
            and hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == digest
            and not any(r is not row and (r.get("quote") == row["quote"]
                        or str(r.get("data_hex")).lower() == row["data_hex"]) for r in rows))


def review(root, now):
    request, release = root / REQUEST, root / RELEASE
    try:
        if not request.exists() and not request.is_symlink():
            return Review("hold" if release.exists() or release.is_symlink() else "off")
        record = _read(request)
        if not _verified(record, now) or not _matches(_read(root / "pay_log.json"), record["row_sha256"]):
            return Review("hold")
        if not release.exists() and not release.is_symlink():
            return Review("review")
        approval = _read(release)
        if (isinstance(approval, dict) and set(approval) == {"row_sha256", "allowed_skus"}
                and approval["row_sha256"] == record["row_sha256"]):
            skus = approval["allowed_skus"]
            if (isinstance(skus, list) and skus and SOY not in skus
                    and all(re.fullmatch("G[0-9a-f]{8}", s) for s in skus) and len(set(skus)) == len(skus)):
                return Review("released", frozenset(skus))
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    return Review("hold")
