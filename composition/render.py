from composition.erasures import list_active_masks
from composition.layers import load_layers
from composition.trims import list_trim_exclusions


def visible_layer_stacks(db, round_id, layout):
    masks = list_active_masks(db, round_id)
    exclusions = list_trim_exclusions(db, round_id)
    stacks = {cell: [] for cell in layout.cells}
    for layer in load_layers(db, round_id):
        if (layer.cell, layer.origin) in masks:
            continue
        if (layer.cell, layer.origin) in exclusions:
            continue
        stacks[layer.cell].append(layer)
    return {cell: tuple(layers) for cell, layers in stacks.items()}


def top_visible_layer(stack):
    return stack[-1] if stack else None


def render_wall(layout, stacks):
    cells = []
    for cell in layout.cells:
        top = top_visible_layer(stacks[cell])
        cells.append({'cell': cell, 'color': None if top is None else top.color,
                      'origin': None if top is None else top.origin.as_dict()})
    return cells
