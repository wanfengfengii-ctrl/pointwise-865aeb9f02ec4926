from dataclasses import dataclass
import json

from intake.identity import checked_id
from intake.transaction import BusinessError

COLOR_CODES = frozenset({'BLUE', 'RED', 'GREEN'})


@dataclass(frozen=True)
class CellLayout:
    cells: tuple[str, ...]

    def select(self, values):
        names = _cell_names(values, 'invalid_region')
        if not set(names).issubset(self.cells):
            raise BusinessError('invalid_region')
        return names


def _cell_names(values, error):
    if not isinstance(values, list) or not values:
        raise BusinessError(error)
    try:
        names = tuple(checked_id(name) for name in values)
    except BusinessError as exc:
        raise BusinessError(error) from exc
    if len(set(names)) != len(names):
        raise BusinessError(error)
    return names


def validate_layout(cells):
    return CellLayout(_cell_names(cells, 'invalid_layout'))


def validate_color(value):
    if not isinstance(value, str) or value not in COLOR_CODES:
        raise BusinessError('invalid_color')
    return value


def install_layout_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS wall_layouts (
        round_id TEXT PRIMARY KEY NOT NULL REFERENCES rounds(round_id),
        cells TEXT NOT NULL
    )''')


def store_layout(db, round_id, layout):
    db.execute('INSERT INTO wall_layouts (round_id, cells) VALUES (?, ?)',
               (round_id, json.dumps(layout.cells, ensure_ascii=False)))


def load_layout(db, round_id):
    row = db.execute('SELECT cells FROM wall_layouts WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        raise BusinessError('round_not_found', 404)
    return CellLayout(tuple(json.loads(row[0])))
