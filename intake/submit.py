from composition.erasures import record_erasure, resolve_targets
from composition.layers import append_paint_layers, make_station_origin
from composition.revisions import next_revision, publish_revision
from intake.identity import UploadKey, checked_id, parse_upload, targets_document, upload_fingerprint
from intake.pending import PendingUpload, clear_pending, get_pending, save_pending
from intake.receipts import UploadReceipt, get_accepted_receipt, save_receipt
from intake.transaction import BusinessError, write_transaction
from wall.layout import load_layout, validate_color


def _check_replay(record, fingerprint):
    if record is not None and record.fingerprint != fingerprint:
        raise BusinessError('parameter_conflict', 409)


def _apply_paint(db, upload):
    key = upload.key
    color = validate_color(upload.color)
    origin = make_station_origin(key.round_id, key.station, key.op_id)
    append_paint_layers(db, origin, upload.cells, color, next_revision(db, key.round_id))
    return {'color': color, 'origin': origin.as_dict()}


def _missing_originals(db, upload):
    missing = resolve_targets(db, upload.key, upload.targets)
    for origin in set(missing.values()):
        original_key = UploadKey(origin.round_id, origin.station, origin.name)
        if get_accepted_receipt(db, original_key) is not None or get_pending(db, original_key) is not None:
            raise BusinessError('invalid_target')
    return missing


def submit_upload(db, round_id, payload):
    upload = parse_upload(payload)
    key = upload.key
    if checked_id(round_id) != key.round_id:
        raise BusinessError('wrong_round')
    fingerprint = upload_fingerprint(upload)
    with write_transaction(db):
        layout = load_layout(db, round_id)
        accepted = get_accepted_receipt(db, key)
        _check_replay(accepted, fingerprint)
        if accepted is not None:
            return accepted.document
        pending = get_pending(db, key)
        _check_replay(pending, fingerprint)
        layout.select(list(upload.cells))
        if upload.kind == 'paint':
            details = _apply_paint(db, upload)
        else:
            missing = _missing_originals(db, upload)
            if missing:
                pending = PendingUpload(key, fingerprint, missing)
                save_pending(db, pending)
                return pending.as_dict()
            record_erasure(db, key, upload.targets)
            details = {'targets': targets_document(upload.targets)}
        release = publish_revision(db, round_id)
        document = {'status': 'accepted', **key.as_dict(), 'kind': upload.kind,
                    'cells': list(upload.cells), 'revision': release.revision, **details}
        save_receipt(db, UploadReceipt(key, fingerprint, document))
        if pending is not None:
            clear_pending(db, key)
        return document
