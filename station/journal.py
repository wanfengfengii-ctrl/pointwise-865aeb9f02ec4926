from dataclasses import dataclass
import json

from intake.identity import canonical_json
from intake.transaction import BusinessError
from wall.releases import WallRelease, formal_reference, get_release


@dataclass(frozen=True)
class StationCheckout:
    round_id: str
    station: str
    number: int
    release: WallRelease


@dataclass(frozen=True)
class StationEdit:
    checkout_number: int
    sequence: int
    payload: dict


def install_station_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS station_checkouts (
        round_id TEXT NOT NULL,
        station TEXT NOT NULL,
        number INTEGER NOT NULL,
        release_sequence INTEGER NOT NULL,
        PRIMARY KEY (round_id, station, number),
        FOREIGN KEY (round_id, release_sequence) REFERENCES wall_releases(round_id, sequence)
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS station_edits (
        round_id TEXT NOT NULL,
        station TEXT NOT NULL,
        op_id TEXT NOT NULL,
        checkout_number INTEGER NOT NULL,
        sequence INTEGER NOT NULL,
        payload TEXT NOT NULL,
        PRIMARY KEY (round_id, station, op_id),
        UNIQUE (round_id, station, sequence),
        FOREIGN KEY (round_id, station, checkout_number)
            REFERENCES station_checkouts(round_id, station, number)
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS station_edits_by_checkout
        ON station_edits (round_id, station, checkout_number, sequence)''')


def save_checkout(db, round_id, station, release):
    prior = db.execute('''SELECT number, release_sequence FROM station_checkouts
        WHERE round_id = ? AND station = ? ORDER BY number DESC LIMIT 1''',
        (round_id, station)).fetchone()
    if prior is not None and prior[1] == release.sequence:
        return StationCheckout(round_id, station, prior[0], release)
    number = 1 if prior is None else prior[0] + 1
    db.execute('''INSERT INTO station_checkouts (round_id, station, number, release_sequence)
        VALUES (?, ?, ?, ?)''', (round_id, station, number, release.sequence))
    return StationCheckout(round_id, station, number, release)


def get_checkout(db, round_id, station, number=None):
    if number is None:
        row = db.execute('''SELECT number, release_sequence FROM station_checkouts
            WHERE round_id = ? AND station = ? ORDER BY number DESC LIMIT 1''',
            (round_id, station)).fetchone()
    else:
        row = db.execute('''SELECT number, release_sequence FROM station_checkouts
            WHERE round_id = ? AND station = ? AND number = ?''',
            (round_id, station, number)).fetchone()
    if row is None:
        raise BusinessError('checkout_not_found', 404)
    release = get_release(db, formal_reference(round_id, row[1]))
    return StationCheckout(round_id, station, row[0], release)


def append_edit(db, checkout, op_id, fields):
    key = (checkout.round_id, checkout.station)
    sequence = db.execute('''SELECT COALESCE(MAX(sequence), 0) + 1 FROM station_edits
        WHERE round_id = ? AND station = ?''', key).fetchone()[0]
    payload = {'round': checkout.round_id, 'station': checkout.station, 'id': op_id, **fields}
    db.execute('''INSERT INTO station_edits (round_id, station, op_id, checkout_number, sequence, payload)
        VALUES (?, ?, ?, ?, ?, ?)''', (*key, op_id, checkout.number, sequence, canonical_json(payload)))
    return StationEdit(checkout.number, sequence, payload)


def list_edits(db, checkout, through=None):
    sql = '''SELECT checkout_number, sequence, payload FROM station_edits
        WHERE round_id = ? AND station = ? AND checkout_number = ?'''
    args = (checkout.round_id, checkout.station, checkout.number)
    if through is not None:
        sql += ' AND sequence <= ?'
        args += (through,)
    rows = db.execute(sql + ' ORDER BY sequence', args)
    return tuple(StationEdit(number, sequence, json.loads(payload)) for number, sequence, payload in rows)


def _find_edit(db, round_id, station, op_id):
    row = db.execute('''SELECT checkout_number, sequence, payload FROM station_edits
        WHERE round_id = ? AND station = ? AND op_id = ?''', (round_id, station, op_id)).fetchone()
    return None if row is None else StationEdit(row[0], row[1], json.loads(row[2]))


def find_edit_replay(db, round_id, station, op_id, parameters):
    edit = _find_edit(db, round_id, station, op_id)
    if edit is not None and any(edit.payload.get(name) != value for name, value in parameters.items()):
        raise BusinessError('parameter_conflict', 409)
    return edit


def get_upload_payload(db, round_id, station, op_id):
    edit = _find_edit(db, round_id, station, op_id)
    if edit is None:
        raise BusinessError('edit_not_found', 404)
    return edit.payload
