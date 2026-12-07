from composition.render import render_wall, visible_layer_stacks
from intake.transaction import BusinessError
from wall.layout import load_layout
from wall.releases import WallRelease, formal_reference, get_release, store_release


def install_revision_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS wall_heads (
        round_id TEXT PRIMARY KEY NOT NULL REFERENCES rounds(round_id),
        sequence INTEGER NOT NULL,
        FOREIGN KEY (round_id, sequence) REFERENCES wall_releases(round_id, sequence)
    )''')


def _get_head(db, round_id):
    row = db.execute('SELECT sequence FROM wall_heads WHERE round_id = ?', (round_id,)).fetchone()
    return None if row is None else row[0]


def next_revision(db, round_id):
    head = _get_head(db, round_id)
    return 0 if head is None else head + 1


def publish_revision(db, round_id):
    layout = load_layout(db, round_id)
    sequence = next_revision(db, round_id)
    release = WallRelease(round_id, sequence, layout, visible_layer_stacks(db, round_id, layout))
    store_release(db, release)
    db.execute('''INSERT INTO wall_heads (round_id, sequence) VALUES (?, ?)
        ON CONFLICT(round_id) DO UPDATE SET sequence = excluded.sequence''', (round_id, sequence))
    return release


def get_formal_revision(db, round_id, reference):
    return get_release(db, reference, expected_round=round_id)


def get_current_wall(db, round_id):
    head = _get_head(db, round_id)
    if head is None:
        raise BusinessError('round_not_found', 404)
    release = get_formal_revision(db, round_id, formal_reference(round_id, head))
    return {'revision': release.revision, 'cells': render_wall(release.layout, release.stacks)}
