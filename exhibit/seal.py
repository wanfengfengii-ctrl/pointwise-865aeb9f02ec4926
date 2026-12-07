from composition.revisions import get_formal_revision
from exhibit.snapshot import build_snapshot, store_snapshot
from intake.identity import checked_id
from intake.transaction import BusinessError, write_transaction


def install_seal_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS seal_requests (
        round_id TEXT NOT NULL,
        request_id TEXT NOT NULL,
        revision_sequence INTEGER NOT NULL,
        sample_id INTEGER NOT NULL UNIQUE REFERENCES exhibit_snapshots(sample_id),
        PRIMARY KEY (round_id, request_id),
        FOREIGN KEY (round_id, revision_sequence) REFERENCES wall_releases(round_id, sequence)
    )''')


def find_seal_request(db, round_id, request_id):
    return db.execute('''SELECT revision_sequence, sample_id FROM seal_requests
        WHERE round_id = ? AND request_id = ?''', (round_id, request_id)).fetchone()


def seal_exhibit(db, round_id, request_id, revision):
    round_id, request_id = map(checked_id, (round_id, request_id))
    with write_transaction(db):
        release = get_formal_revision(db, round_id, revision)
        prior = find_seal_request(db, round_id, request_id)
        if prior is not None:
            if prior[0] != release.sequence:
                raise BusinessError('parameter_conflict', 409)
            return {'sample': str(prior[1]), 'revision': release.revision}
        sample_id = store_snapshot(db, build_snapshot(release))
        db.execute('''INSERT INTO seal_requests (round_id, request_id, revision_sequence, sample_id)
            VALUES (?, ?, ?, ?)''', (round_id, request_id, release.sequence, sample_id))
        return {'sample': str(sample_id), 'revision': release.revision}
