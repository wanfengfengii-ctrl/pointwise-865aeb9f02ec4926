from dataclasses import dataclass
import json

from intake.transaction import BusinessError


@dataclass(frozen=True)
class PaintOrigin:
    kind: str
    round_id: str
    name: str
    station: str | None = None

    def as_dict(self):
        if self.kind == 'base':
            return {'kind': 'base', 'round': self.round_id, 'cell': self.name}
        return {'kind': 'station', 'round': self.round_id, 'station': self.station, 'id': self.name}

    @classmethod
    def from_dict(cls, data):
        if isinstance(data, dict) and data.get('kind') == 'base':
            if set(data) == {'kind', 'round', 'cell'}:
                return make_base_origin(data['round'], data['cell'])
        if isinstance(data, dict) and data.get('kind') == 'station':
            if set(data) == {'kind', 'round', 'station', 'id'}:
                return make_station_origin(data['round'], data['station'], data['id'])
        raise BusinessError('invalid_origin')

    def storage_key(self):
        return json.dumps(self.as_dict(), sort_keys=True, separators=(',', ':'))


@dataclass(frozen=True)
class PaintLayer:
    cell: str
    color: str
    origin: PaintOrigin


def make_base_origin(round_id, cell):
    return PaintOrigin('base', round_id, cell)


def make_station_origin(round_id, station, op_id):
    return PaintOrigin('station', round_id, op_id, station)


def install_layer_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS paint_layers (
        round_id TEXT NOT NULL REFERENCES rounds(round_id),
        cell TEXT NOT NULL,
        origin TEXT NOT NULL,
        color TEXT NOT NULL,
        sequence INTEGER NOT NULL,
        PRIMARY KEY (round_id, cell, origin),
        UNIQUE (round_id, cell, sequence)
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS paint_layers_by_origin
        ON paint_layers (round_id, origin)''')


def _insert_layers(db, layers, sequence):
    db.executemany('''INSERT INTO paint_layers (round_id, cell, origin, color, sequence)
        VALUES (?, ?, ?, ?, ?)''', (
        (layer.origin.round_id, layer.cell, layer.origin.storage_key(), layer.color, sequence)
        for layer in layers
    ))


def append_base_layers(db, layers):
    _insert_layers(db, layers, 0)


def append_paint_layers(db, origin, cells, color, sequence):
    _insert_layers(db, (PaintLayer(cell, color, origin) for cell in cells), sequence)


def find_paint_layer(db, round_id, cell, origin):
    row = db.execute('''SELECT color FROM paint_layers
        WHERE round_id = ? AND cell = ? AND origin = ?''',
        (round_id, cell, origin.storage_key())).fetchone()
    return None if row is None else PaintLayer(cell, row[0], origin)


def paint_origin_exists(db, round_id, origin):
    return db.execute('''SELECT 1 FROM paint_layers
        WHERE round_id = ? AND origin = ? LIMIT 1''',
        (round_id, origin.storage_key())).fetchone() is not None


def load_layers(db, round_id):
    rows = db.execute('''SELECT cell, color, origin FROM paint_layers
        WHERE round_id = ? ORDER BY sequence, cell''', (round_id,))
    return tuple(PaintLayer(cell, color, PaintOrigin.from_dict(json.loads(origin)))
                 for cell, color, origin in rows)
