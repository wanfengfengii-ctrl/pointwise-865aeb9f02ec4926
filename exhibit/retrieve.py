from exhibit.snapshot import load_snapshot
from intake.transaction import BusinessError


def retrieve_exhibit(db, sample):
    if (not isinstance(sample, str) or len(sample) > 19 or not sample.isascii()
            or not sample.isdecimal() or sample.startswith('0')):
        raise BusinessError('sample_not_found', 404)
    sample_id = int(sample)
    snapshot = load_snapshot(db, sample_id) if sample_id < 2**63 else None
    if snapshot is None:
        raise BusinessError('sample_not_found', 404)
    return {'sample': sample, **snapshot.as_dict()}
