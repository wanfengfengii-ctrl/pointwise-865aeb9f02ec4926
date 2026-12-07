from composition.erasures import record_erasure, resolve_targets
from composition.layers import append_paint_layers, make_station_origin
from composition.revisions import next_revision, publish_revision
from composition.trims import (ADMISSION_BUNDLED, TrimRecord, admission_policy, find_trim_for_target,
                               get_trim, save_trim)
from intake.identity import (UploadKey, canonical_json, checked_id, parse_upload, targets_document,
                             upload_fingerprint)
from intake.pending import PendingUpload, clear_pending, get_pending, save_pending
from intake.receipts import UploadReceipt, get_accepted_receipt, save_receipt
from intake.transaction import BusinessError, write_transaction
from station.journal import get_upload_payload
from wall.layout import load_layout, validate_color


def _check_replay(record, fingerprint):
    if record is not None and record.fingerprint != fingerprint:
        raise BusinessError('parameter_conflict', 409)


def _apply_paint(db, upload, cells=None):
    key = upload.key
    color = validate_color(upload.color)
    origin = make_station_origin(key.round_id, key.station, key.op_id)
    region = tuple(upload.cells if cells is None else cells)
    append_paint_layers(db, origin, region, color, next_revision(db, key.round_id))
    return {'color': color, 'origin': origin.as_dict()}


def _missing_originals(db, upload):
    missing = resolve_targets(db, upload.key, upload.targets)
    for origin in set(missing.values()):
        original_key = UploadKey(origin.round_id, origin.station, origin.name)
        if get_accepted_receipt(db, original_key) is not None or get_pending(db, original_key) is not None:
            raise BusinessError('invalid_target')
    return missing


def _paint_fingerprint(upload):
    paint_doc = {**upload.key.as_dict(), 'kind': 'paint',
                 'cells': list(upload.cells), 'color': upload.color}
    return canonical_json(paint_doc)


def _read_trim_original(upload, layout):
    target = upload.target
    original = upload.original
    if original.get('kind') != 'paint' or not isinstance(original.get('cells'), list):
        raise BusinessError('invalid_original')
    try:
        original_key = UploadKey(checked_id(original['round']), checked_id(original['station']),
                                 checked_id(original['id']))
        original_cells = tuple(checked_id(cell) for cell in original['cells'])
        color = validate_color(original['color'])
    except BusinessError as exc:
        raise BusinessError('invalid_original') from exc
    if original_key != target:
        raise BusinessError('invalid_target', 409)
    trim_cells = set(upload.cells)
    if not trim_cells or not trim_cells.issubset(original_cells) or trim_cells == set(original_cells):
        raise BusinessError('invalid_region')
    layout.select(list(original_cells))
    return original_key, original_cells, color, canonical_json(original)


def _apply_trim(db, upload, fingerprint, layout):
    key = upload.key
    target = upload.target
    if target.round_id != key.round_id or target.station != key.station:
        raise BusinessError('wrong_round', 409)
    layout.select(list(upload.cells))
    _, _, _, original_fingerprint = _read_trim_original(upload, layout)

    prior_trim = get_trim(db, key)
    if prior_trim is not None:
        if prior_trim.fingerprint != fingerprint:
            raise BusinessError('parameter_conflict', 409)
        return get_accepted_receipt(db, key).document

    target_trim = find_trim_for_target(db, target)
    if target_trim is not None:
        # 另一收回号再收同一原笔，或同号改参：一律 409
        raise BusinessError('parameter_conflict', 409)

    paint_receipt = get_accepted_receipt(db, target)
    if paint_receipt is not None and paint_receipt.fingerprint != original_fingerprint:
        raise BusinessError('parameter_conflict', 409)
    if paint_receipt is None:
        # 原笔尚未首纳：收回所附原件须与该站登记的原画笔相符
        registered = get_upload_payload(db, target.round_id, target.station, target.op_id)
        if registered.get('kind') != 'paint' or canonical_json(registered) != original_fingerprint:
            raise BusinessError('parameter_conflict', 409)

    policy = admission_policy(db, key.round_id)
    admitted_original = False
    if paint_receipt is None and policy == ADMISSION_BUNDLED:
        paint_envelope = parse_upload(upload.original)
        paint_fingerprint = _paint_fingerprint(paint_envelope)
        retained = [cell for cell in paint_envelope.cells if cell not in set(upload.cells)]
        _apply_paint(db, paint_envelope, retained)
        admitted_original = True

    save_trim(db, TrimRecord(key, target, tuple(upload.cells), upload.original, fingerprint))
    release = publish_revision(db, key.round_id)

    if admitted_original:
        paint_document = {'status': 'accepted', **target.as_dict(), 'kind': 'paint',
                          'cells': list(paint_envelope.cells),
                          'revision': release.revision,
                          'color': paint_envelope.color,
                          'origin': make_station_origin(target.round_id, target.station,
                                                        target.op_id).as_dict()}
        save_receipt(db, UploadReceipt(target, paint_fingerprint, paint_document))

    document = {'status': 'accepted', **key.as_dict(), 'kind': 'trim',
                'cells': list(upload.cells), 'revision': release.revision,
                'target': target.as_dict(), 'admitted_original': admitted_original}
    save_receipt(db, UploadReceipt(key, fingerprint, document))
    return document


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
        if upload.kind == 'trim':
            return _apply_trim(db, upload, fingerprint, layout)
        layout.select(list(upload.cells))
        if upload.kind == 'paint':
            existing_trim = find_trim_for_target(db, key)
            if existing_trim is not None:
                if existing_trim.original != upload.as_dict():
                    raise BusinessError('parameter_conflict', 409)
                details = _apply_paint(db, upload,
                                       [cell for cell in upload.cells if cell not in set(existing_trim.cells)])
            else:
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
