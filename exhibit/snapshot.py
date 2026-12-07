from dataclasses import dataclass
import json

from composition.layers import PaintOrigin
from exhibit.print_grid import PrintCell, build_print_grid, build_provenance
from intake.identity import canonical_json
from wall.releases import WallRelease


@dataclass(frozen=True)
class ExhibitSnapshot:
    revision: dict
    cells: tuple[PrintCell, ...]
    provenance: dict

    def as_dict(self):
        return {'revision': self.revision, 'cells': [cell.as_dict() for cell in self.cells],
                'provenance': self.provenance}


def install_snapshot_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS exhibit_snapshots (
        sample_id INTEGER PRIMARY KEY,
        round_id TEXT NOT NULL,
        revision_sequence INTEGER NOT NULL,
        document TEXT NOT NULL,
        FOREIGN KEY (round_id, revision_sequence) REFERENCES wall_releases(round_id, sequence)
    )''')


def build_snapshot(release: WallRelease):
    grid = build_print_grid(release)
    return ExhibitSnapshot(release.revision, grid, build_provenance(release, grid))


def store_snapshot(db, snapshot):
    cursor = db.execute('''INSERT INTO exhibit_snapshots (round_id, revision_sequence, document)
        VALUES (?, ?, ?)''', (snapshot.revision['round'], snapshot.revision['seq'],
                              canonical_json(snapshot.as_dict())))
    return cursor.lastrowid


def load_snapshot(db, sample_id):
    row = db.execute('SELECT document FROM exhibit_snapshots WHERE sample_id = ?', (sample_id,)).fetchone()
    if row is None:
        return None
    document = json.loads(row[0])
    cells = tuple(PrintCell(cell['cell'], cell['color'], None if cell['origin'] is None
                            else PaintOrigin.from_dict(cell['origin'])) for cell in document['cells'])
    return ExhibitSnapshot(document['revision'], cells, document['provenance'])
