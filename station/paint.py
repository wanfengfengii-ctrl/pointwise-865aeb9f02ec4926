from intake.identity import checked_id
from intake.transaction import write_transaction
from station.journal import append_edit, find_edit_replay, get_checkout
from station.view import render_edit_result
from wall.layout import validate_color


def paint(db, round_id, station, op_id, cells, color):
    round_id, station, op_id = map(checked_id, (round_id, station, op_id))
    color = validate_color(color)
    parameters = {'kind': 'paint', 'cells': cells, 'color': color}
    with write_transaction(db):
        prior = find_edit_replay(db, round_id, station, op_id, parameters)
        if prior is not None:
            return render_edit_result(db, prior)
        work = get_checkout(db, round_id, station)
        selected = work.release.layout.select(cells)
        edit = append_edit(db, work, op_id, {**parameters, 'cells': list(selected)})
        return render_edit_result(db, edit)
