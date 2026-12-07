from dataclasses import dataclass
import json
import os

from composition.layers import PaintOrigin
from intake.identity import UploadKey, canonical_json
from intake.transaction import BusinessError


ADMISSION_SEPARATE = 'separate'
ADMISSION_BUNDLED = 'bundled'
POLICIES = frozenset({ADMISSION_SEPARATE, ADMISSION_BUNDLED})


def install_policy_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS admission_policy (
        round_id TEXT PRIMARY KEY NOT NULL,
        policy TEXT NOT NULL CHECK (policy IN ('separate', 'bundled'))
    )''')


def configure_admission_policy(db, round_id, policy):
    if policy not in POLICIES:
        raise BusinessError('invalid_policy')
    db.execute('''INSERT INTO admission_policy (round_id, policy) VALUES (?, ?)
        ON CONFLICT(round_id) DO UPDATE SET policy = excluded.policy''', (round_id, policy))


def admission_policy(db, round_id):
    row = db.execute('SELECT policy FROM admission_policy WHERE round_id = ?', (round_id,)).fetchone()
    if row is not None:
        return row[0]
    env = os.environ.get('MURAL_ADMISSION_POLICY')
    if env in POLICIES:
        return env
    return ADMISSION_SEPARATE


@dataclass(frozen=True)
class TrimRecord:
    key: UploadKey
    target: UploadKey
    cells: tuple[str, ...]
    original: dict
    fingerprint: str


def install_trim_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS trims (
        round_id TEXT NOT NULL REFERENCES rounds(round_id),
        station TEXT NOT NULL,
        op_id TEXT NOT NULL,
        target_station TEXT NOT NULL,
        target_id TEXT NOT NULL,
        cells TEXT NOT NULL,
        original TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        PRIMARY KEY (round_id, station, op_id),
        UNIQUE (round_id, target_station, target_id)
    )''')

def save_trim(db, record):
    db.execute('''INSERT INTO trims
        (round_id, station, op_id, target_station, target_id, cells, original, fingerprint)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
               (record.key.round_id, record.key.station, record.key.op_id,
                record.target.station, record.target.op_id, canonical_json(list(record.cells)),
                canonical_json(record.original), record.fingerprint))


def get_trim(db, key):
    row = db.execute('''SELECT target_station, target_id, cells, original, fingerprint
        FROM trims WHERE round_id = ? AND station = ? AND op_id = ?''',
                     key.sql_values()).fetchone()
    if row is None:
        return None
    return TrimRecord(key, UploadKey(key.round_id, row[0], row[1]),
                      tuple(json.loads(row[2])), json.loads(row[3]), row[4])


def find_trim_for_target(db, target):
    row = db.execute('''SELECT station, op_id, cells, original, fingerprint
        FROM trims WHERE round_id = ? AND target_station = ? AND target_id = ?''',
                     target.sql_values()).fetchone()
    if row is None:
        return None
    key = UploadKey(target.round_id, row[0], row[1])
    return TrimRecord(key, target, tuple(json.loads(row[2])), json.loads(row[3]), row[4])


def list_trim_exclusions(db, round_id):
    rows = db.execute('SELECT target_station, target_id, cells FROM trims WHERE round_id = ?',
                      (round_id,))
    exclusions = set()
    for station, op_id, text in rows:
        origin = PaintOrigin('station', round_id, op_id, station)
        for cell in json.loads(text):
            exclusions.add((cell, origin))
    return exclusions
