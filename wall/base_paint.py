from composition.layers import PaintLayer, make_base_origin
from intake.transaction import BusinessError
from wall.layout import validate_color


def normalize_base_paint(layout, base):
    if not isinstance(base, dict) or not set(base).issubset(layout.cells):
        raise BusinessError('invalid_base')
    result = {}
    for cell in layout.cells:
        color = base.get(cell)
        result[cell] = None if color is None else validate_color(color)
    return result


def build_base_layers(round_id, base):
    return tuple(PaintLayer(cell, color, make_base_origin(round_id, cell))
                 for cell, color in base.items() if color is not None)
