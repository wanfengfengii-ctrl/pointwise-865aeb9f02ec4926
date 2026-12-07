from dataclasses import dataclass
import json

from intake.identity import UploadKey, canonical_json
from intake.pending import get_pending
from intake.transaction import BusinessError


@dataclass(frozen=True)
class UploadReceipt:
    key: UploadKey
    fingerprint: str
    document: dict


def install_receipt_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS upload_receipts (
        round_id TEXT NOT NULL REFERENCES rounds(round_id),
        station TEXT NOT NULL,
        op_id TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        receipt TEXT NOT NULL,
        PRIMARY KEY (round_id, station, op_id)
    )''')


def save_receipt(db, receipt):
    db.execute('''INSERT INTO upload_receipts (round_id, station, op_id, fingerprint, receipt)
        VALUES (?, ?, ?, ?, ?)''',
        (*receipt.key.sql_values(), receipt.fingerprint, canonical_json(receipt.document)))


def get_accepted_receipt(db, key):
    row = db.execute('''SELECT fingerprint, receipt FROM upload_receipts
        WHERE round_id = ? AND station = ? AND op_id = ?''', key.sql_values()).fetchone()
    if row is None:
        return None
    return UploadReceipt(key, row[0], json.loads(row[1]))


def lookup_receipt(db, key):
    accepted = get_accepted_receipt(db, key)
    if accepted is not None:
        return accepted.document
    pending = get_pending(db, key)
    if pending is not None:
        return pending.as_dict()
    raise BusinessError('receipt_not_found', 404)
