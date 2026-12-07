from dataclasses import dataclass
import json

from composition.layers import PaintOrigin
from intake.identity import UploadKey, canonical_json, targets_document


@dataclass(frozen=True)
class PendingUpload:
    key: UploadKey
    fingerprint: str
    missing: dict[str, PaintOrigin]

    def as_dict(self):
        return {'status': 'pending', **self.key.as_dict(), 'missing': targets_document(self.missing)}


def install_pending_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS pending_uploads (
        round_id TEXT NOT NULL REFERENCES rounds(round_id),
        station TEXT NOT NULL,
        op_id TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        missing TEXT NOT NULL,
        PRIMARY KEY (round_id, station, op_id)
    )''')


def get_pending(db, key):
    row = db.execute('''SELECT fingerprint, missing FROM pending_uploads
        WHERE round_id = ? AND station = ? AND op_id = ?''', key.sql_values()).fetchone()
    if row is None:
        return None
    missing = {cell: PaintOrigin.from_dict(origin) for cell, origin in json.loads(row[1]).items()}
    return PendingUpload(key, row[0], missing)


def save_pending(db, pending):
    db.execute('''INSERT INTO pending_uploads (round_id, station, op_id, fingerprint, missing)
        VALUES (?, ?, ?, ?, ?) ON CONFLICT(round_id, station, op_id)
        DO UPDATE SET missing = excluded.missing''',
        (*pending.key.sql_values(), pending.fingerprint, canonical_json(targets_document(pending.missing))))


def clear_pending(db, key):
    db.execute('DELETE FROM pending_uploads WHERE round_id = ? AND station = ? AND op_id = ?',
               key.sql_values())
