from intake.identity import checked_id, targets_document
from intake.transaction import write_transaction
from station.journal import append_edit, find_edit_replay, get_checkout
from station.view import render_edit_result, render_station_view


def capture_erase_targets(frame, cells):
    return {cell: frame.visible_origin(cell) for cell in cells}


def erase(db, round_id, station, op_id, cells):
    round_id, station, op_id = map(checked_id, (round_id, station, op_id))
    with write_transaction(db):
        parameters = {'kind': 'erase', 'cells': cells}
        prior = find_edit_replay(db, round_id, station, op_id, parameters)
        if prior is not None:
            return render_edit_result(db, prior)
        work = get_checkout(db, round_id, station)
        selected = work.release.layout.select(cells)
        before = render_station_view(db, work)
        targets = capture_erase_targets(before, selected)
        edit = append_edit(db, work, op_id, {'kind': 'erase', 'cells': list(selected),
                                            'targets': targets_document(targets)})
        return render_edit_result(db, edit)
