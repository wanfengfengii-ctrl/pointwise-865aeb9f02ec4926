from composition.layers import append_base_layers
from composition.revisions import publish_revision
from intake.identity import canonical_json, checked_id
from intake.transaction import BusinessError, write_transaction
from wall.base_paint import build_base_layers, normalize_base_paint
from wall.layout import store_layout, validate_layout
from wall.releases import formal_reference


def install_round_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS rounds (
        round_id TEXT PRIMARY KEY NOT NULL,
        parameters TEXT NOT NULL,
        initial_sequence INTEGER NOT NULL
    )''')


def open_round(db, round_id, cells, base):
    round_id = checked_id(round_id)
    layout = validate_layout(cells)
    base = normalize_base_paint(layout, base)
    parameters = canonical_json({'cells': layout.cells, 'base': base})
    with write_transaction(db):
        prior = db.execute('SELECT parameters, initial_sequence FROM rounds WHERE round_id = ?',
                           (round_id,)).fetchone()
        if prior is not None:
            if prior[0] != parameters:
                raise BusinessError('parameter_conflict', 409)
            return {'revision': formal_reference(round_id, prior[1])}
        db.execute('INSERT INTO rounds (round_id, parameters, initial_sequence) VALUES (?, ?, 0)',
                   (round_id, parameters))
        store_layout(db, round_id, layout)
        append_base_layers(db, build_base_layers(round_id, base))
        release = publish_revision(db, round_id)
        return {'revision': release.revision}
