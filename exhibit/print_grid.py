from dataclasses import dataclass
from hashlib import sha256

from composition.layers import PaintOrigin
from composition.render import top_visible_layer
from intake.identity import canonical_json
from wall.releases import WallRelease


@dataclass(frozen=True)
class PrintCell:
    cell: str
    color: str | None
    origin: PaintOrigin | None

    def as_dict(self):
        return {'cell': self.cell, 'color': self.color,
                'origin': None if self.origin is None else self.origin.as_dict()}


def build_print_grid(release: WallRelease):
    grid = []
    for cell in release.layout.cells:
        top = top_visible_layer(release.stacks[cell])
        if top is None:
            grid.append(PrintCell(cell, None, None))
        else:
            grid.append(PrintCell(cell, top.color, top.origin))
    return tuple(grid)


def build_provenance(release: WallRelease, cells):
    basis = {'revision': release.revision, 'cells': [cell.as_dict() for cell in cells]}
    digest = sha256(canonical_json(basis).encode('utf-8')).hexdigest()
    return {'revision': release.revision, 'sha256': digest}
