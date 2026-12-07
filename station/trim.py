from intake.identity import checked_id
from intake.transaction import BusinessError, write_transaction
from station.journal import append_edit, find_edit_replay, get_checkout, list_edits
from station.view import render_edit_result
from wall.layout import validate_color


def find_local_trim(db, checkout, target_id):
    for edit in list_edits(db, checkout):
        payload = edit.payload
        if payload.get('kind') == 'trim' and payload['target']['id'] == target_id:
            return edit
    return None


def _current_paint_edit(db, checkout, target_id):
    for edit in list_edits(db, checkout):
        if edit.payload['id'] == target_id:
            if edit.payload.get('kind') != 'paint':
                raise BusinessError('trim_target_invalid', 409)
            return edit
    raise BusinessError('edit_not_found', 404)


def trim(db, round_id, station, op_id, target_id, cells):
    round_id, station, op_id, target_id = map(checked_id, (round_id, station, op_id, target_id))
    with write_transaction(db):
        prior = find_edit_replay(db, round_id, station, op_id,
                                 {'kind': 'trim',
                                  'target': {'round': round_id, 'station': station, 'id': target_id}})
        if prior is not None:
            stored_cells = prior.payload.get('cells')
            selected = get_checkout(db, round_id, station).release.layout.select(cells)
            if stored_cells != list(selected):
                raise BusinessError('parameter_conflict', 409)
            return render_edit_result(db, prior)
        work = get_checkout(db, round_id, station)
        selected = work.release.layout.select(cells)
        target_edit = _current_paint_edit(db, work, target_id)
        original = target_edit.payload
        original_cells = tuple(original['cells'])
        selected_set = set(selected)
        if not selected_set.issubset(original_cells) or selected_set == set(original_cells):
            raise BusinessError('invalid_region')
        if find_local_trim(db, work, target_id) is not None:
            raise BusinessError('already_trimmed', 409)
        validate_color(original['color'])
        payload = {'round': round_id, 'station': station, 'id': op_id,
                   'kind': 'trim', 'target': {'round': round_id, 'station': station,
                                              'id': target_id},
                   'cells': list(selected), 'original': original}
        edit = append_edit(db, work, op_id, payload)
        return render_edit_result(db, edit)
