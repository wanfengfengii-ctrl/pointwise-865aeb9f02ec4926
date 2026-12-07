from dataclasses import dataclass
import json

from composition.layers import PaintLayer, PaintOrigin
from intake.identity import canonical_json, checked_id, require_fields
from intake.transaction import BusinessError
from wall.layout import CellLayout


def formal_reference(round_id, sequence):
    return {'scope': 'formal', 'round': round_id, 'seq': sequence}


def _read_reference(ref):
    if not isinstance(ref, dict) or ref.get('scope') != 'formal':
        raise BusinessError('formal_revision_required')
    require_fields(ref, 'scope', 'round', 'seq')
    seq = ref['seq']
    if type(seq) is not int or not 0 <= seq < 2**63:
        raise BusinessError('invalid_revision')
    return checked_id(ref['round']), seq


@dataclass(frozen=True)
class WallRelease:
    round_id: str
    sequence: int
    layout: CellLayout
    stacks: dict[str, tuple[PaintLayer, ...]]

    @property
    def revision(self):
        return formal_reference(self.round_id, self.sequence)


def install_release_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS wall_releases (
        round_id TEXT NOT NULL REFERENCES rounds(round_id),
        sequence INTEGER NOT NULL,
        stacks TEXT NOT NULL,
        PRIMARY KEY (round_id, sequence)
    )''')


def store_release(db, release):
    ordered_stacks = []
    for cell in release.layout.cells:
        layers = [[layer.color, layer.origin.as_dict()] for layer in release.stacks[cell]]
        ordered_stacks.append([cell, layers])
    db.execute('INSERT INTO wall_releases (round_id, sequence, stacks) VALUES (?, ?, ?)',
               (release.round_id, release.sequence, canonical_json(ordered_stacks)))


def get_release(db, ref, expected_round=None):
    round_id, seq = _read_reference(ref)
    if expected_round is not None and round_id != expected_round:
        raise BusinessError('wrong_round')
    row = db.execute('SELECT stacks FROM wall_releases WHERE round_id = ? AND sequence = ?',
                     (round_id, seq)).fetchone()
    if row is None:
        raise BusinessError('revision_not_found', 404)
    stacks = {
        cell: tuple(PaintLayer(cell, color, PaintOrigin.from_dict(origin))
                    for color, origin in layers)
        for cell, layers in json.loads(row[0])
    }
    return WallRelease(round_id, seq, CellLayout(tuple(stacks)), stacks)
