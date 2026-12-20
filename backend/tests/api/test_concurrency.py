from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .conftest import image_bytes


def test_parallel_uploads_keep_a_single_valid_chain(flat, client):
    inspection = flat.inspection()
    elements = [e["id"] for room in inspection["rooms"] for e in room["elements"]]
    photo = image_bytes(size=(600, 400))
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(lambda element: flat.upload(inspection["id"], element, photo), elements[:8]))
    assert [r.status_code for r in responses] == [201] * 8
    events = flat.tenant.get(f"/api/inspections/{inspection['id']}/events").json()
    assert [e["seq"] for e in events] == list(range(1, 10))
    seal = flat.close(inspection["id"])
    result = client.get(f"/api/public/verify/{inspection['id']}", params={"r": seal["root_hash"]}).json()
    assert (result["result"], result["photo_count"]) == ("INTEGRO", 8)
