from dataclasses import dataclass

from composition.layers import PaintLayer, make_station_origin
from composition.render import render_wall, top_visible_layer
from station.journal import StationCheckout, get_checkout, list_edits


@dataclass(frozen=True)
class LocalFrame:
    checkout: StationCheckout
    sequence: int
    stacks: dict[str, list[PaintLayer]]

    def visible_origin(self, cell):
        top = top_visible_layer(self.stacks[cell])
        return None if top is None else top.origin

    def as_dict(self):
        checkout = self.checkout
        return {
            'revision': {'scope': 'local', 'round': checkout.round_id, 'station': checkout.station,
                         'checkout': checkout.number, 'seq': self.sequence},
            'source_revision': checkout.release.revision,
            'cells': render_wall(checkout.release.layout, self.stacks),
        }


def render_station_view(db, checkout, through=None):
    stacks = {cell: list(layers) for cell, layers in checkout.release.stacks.items()}
    sequence = 0
    for edit in list_edits(db, checkout, through):
        payload = edit.payload
        sequence = edit.sequence
        kind = payload['kind']
        if kind == 'paint':
            origin = make_station_origin(checkout.round_id, checkout.station, payload['id'])
            for cell in payload['cells']:
                stacks[cell].append(PaintLayer(cell, payload['color'], origin))
        elif kind == 'trim':
            reference = payload['target']
            origin = make_station_origin(checkout.round_id, reference['station'], reference['id'])
            for cell in payload['cells']:
                stacks[cell] = [layer for layer in stacks[cell] if layer.origin != origin]
        else:
            for cell in payload['cells']:
                if stacks[cell]:
                    stacks[cell].pop()
    return LocalFrame(checkout, sequence, stacks)


def render_edit_result(db, edit):
    payload = edit.payload
    checkout = get_checkout(db, payload['round'], payload['station'], edit.checkout_number)
    frame = render_station_view(db, checkout, through=edit.sequence)
    return {'frame': frame.as_dict(), 'sequence': edit.sequence, 'payload': payload}
