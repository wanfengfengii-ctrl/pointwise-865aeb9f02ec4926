from dataclasses import dataclass
import json

from composition.erasures import deactivate_erasure, get_erasure
from composition.revisions import publish_revision
from intake.identity import UploadKey, canonical_json, checked_id
from intake.pending import get_pending
from intake.transaction import BusinessError, write_transaction


@dataclass(frozen=True)
class RetractionReceipt:
    round_id: str
    op_id: str
    target: UploadKey
    revision: dict

    def as_dict(self):
        return {'status': 'accepted', 'round': self.round_id, 'id': self.op_id,
                'target': self.target.as_dict(), 'revision': self.revision}


def install_retraction_store(db):
    db.execute('''CREATE TABLE IF NOT EXISTS retractions (
        round_id TEXT NOT NULL REFERENCES rounds(round_id),
        op_id TEXT NOT NULL,
        target_station TEXT NOT NULL,
        target_id TEXT NOT NULL,
        receipt TEXT NOT NULL,
        PRIMARY KEY (round_id, op_id),
        FOREIGN KEY (round_id, target_station, target_id) REFERENCES erasures(round_id, station, op_id)
    )''')


def retract_erasure(db, round_id, op_id, target):
    round_id, op_id = map(checked_id, (round_id, op_id))
    if target.round_id != round_id:
        raise BusinessError('wrong_round')
    with write_transaction(db):
        prior = db.execute('''SELECT target_station, target_id, receipt FROM retractions
            WHERE round_id = ? AND op_id = ?''', (round_id, op_id)).fetchone()
        if prior is not None:
            if prior[:2] != (target.station, target.op_id):
                raise BusinessError('parameter_conflict', 409)
            return json.loads(prior[2])
        effect = get_erasure(db, target)
        if effect is None:
            if get_pending(db, target) is not None:
                raise BusinessError('target_pending', 409)
            raise BusinessError('eraser_not_found', 404)
        if not effect.active:
            raise BusinessError('already_retracted', 409)
        deactivate_erasure(db, target)
        release = publish_revision(db, round_id)
        receipt = RetractionReceipt(round_id, op_id, target, release.revision).as_dict()
        db.execute('''INSERT INTO retractions (round_id, op_id, target_station, target_id, receipt)
            VALUES (?, ?, ?, ?, ?)''', (round_id, op_id, target.station, target.op_id, canonical_json(receipt)))
        return receipt
