from dataclasses import dataclass
import json

from composition.layers import PaintOrigin, find_paint_layer, paint_origin_exists
from intake.identity import UploadKey, canonical_json, targets_document
from intake.transaction import BusinessError


@dataclass(frozen=True)
class EraseEffect:
    key: UploadKey
    targets: dict[str, PaintOrigin | None]
    active: bool


def install_erase_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS erasures (
        round_id TEXT NOT NULL REFERENCES rounds(round_id),
        station TEXT NOT NULL,
        op_id TEXT NOT NULL,
        active INTEGER NOT NULL CHECK (active IN (0, 1)),
        targets TEXT NOT NULL,
        PRIMARY KEY (round_id, station, op_id)
    )''')


def resolve_targets(db, key, targets):
    missing = {}
    for cell, origin in targets.items():
        if origin is None:
            continue
        if origin.round_id != key.round_id:
            raise BusinessError('invalid_target')
        if origin.kind == 'station' and (origin.station, origin.name) == (key.station, key.op_id):
            raise BusinessError('invalid_target')
        if find_paint_layer(db, key.round_id, cell, origin) is not None:
            continue
        if origin.kind != 'station' or origin.station != key.station:
            raise BusinessError('invalid_target')
        if paint_origin_exists(db, key.round_id, origin):
            raise BusinessError('invalid_target')
        missing[cell] = origin
    return missing


def record_erasure(db, key, targets):
    db.execute('''INSERT INTO erasures (round_id, station, op_id, active, targets)
        VALUES (?, ?, ?, 1, ?)''', (*key.sql_values(), canonical_json(targets_document(targets))))


def _decode_targets(text):
    return {cell: None if origin is None else PaintOrigin.from_dict(origin)
            for cell, origin in json.loads(text).items()}


def get_erasure(db, key):
    row = db.execute('''SELECT active, targets FROM erasures
        WHERE round_id = ? AND station = ? AND op_id = ?''', key.sql_values()).fetchone()
    if row is None:
        return None
    return EraseEffect(key, _decode_targets(row[1]), bool(row[0]))


def list_active_masks(db, round_id):
    rows = db.execute('SELECT targets FROM erasures WHERE round_id = ? AND active = 1', (round_id,))
    return {(cell, origin) for (text,) in rows for cell, origin in _decode_targets(text).items()
            if origin is not None}


def deactivate_erasure(db, key):
    updated = db.execute('''UPDATE erasures SET active = 0
        WHERE round_id = ? AND station = ? AND op_id = ? AND active = 1''', key.sql_values())
    if updated.rowcount != 1:
        raise BusinessError('already_retracted', 409)
