from intake.identity import checked_id
from intake.transaction import write_transaction
from station.journal import save_checkout
from station.view import render_station_view
from wall.releases import get_release


def checkout(db, round_id, station, revision):
    round_id = checked_id(round_id)
    station = checked_id(station)
    with write_transaction(db):
        release = get_release(db, revision, expected_round=round_id)
        work = save_checkout(db, round_id, station, release)
        return render_station_view(db, work).as_dict()
