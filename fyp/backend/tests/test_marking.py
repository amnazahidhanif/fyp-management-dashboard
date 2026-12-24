from .conftest import auth_header


def by(rows, key, value):
    return [r for r in rows if r[key] == value][0]


def comp(detail, name):
    return [c for c in detail["components"] if c["component_name"] == name][0]


# ---------------------------------------------------------------- access
def test_only_coordinator(client):
    for who in ("student01@fyp.test", "supervisor1@fyp.test"):
        h = auth_header(client, who)
        assert client.get("/coordinator/batches", headers=h).status_code == 403
        assert client.get("/coordinator/schemes", headers=h).status_code == 403
    assert client.get("/coordinator/schemes").status_code == 401


# ---------------------------------------------------------------- seeded data and locks
def test_seeded_batches_and_schemes(client, coord):
    batches = client.get("/coordinator/batches", headers=coord).json()
    assert [b["batch_name"] for b in batches][:3] == ["Fall 22", "Fall 23", "Fall 24"]
    f22, f23, f24 = batches[:3]
    assert f22["has_results"] and f23["has_results"] and not f24["has_results"]
    assert f22["students"] == 8 and f23["students"] >= 24 and f24["students"] >= 8   # sign-up tests may add some
    assert f23["groups"] == 8 and f23["scheme_label"] == "FYP Marking Scheme v2"

    schemes = client.get("/coordinator/schemes", headers=coord).json()
    assert [(s["version_no"], s["state"]) for s in schemes[:2]] == [(1, "Locked"), (2, "Locked")]
    assert all(s["total_weight"] == 100 for s in schemes[:2])

    d = client.get(f"/coordinator/schemes/{f23['scheme_id']}", headers=coord).json()
    assert d["locked"] and d["complete"] and d["problems"] == []
    assert d["phase_weights"] == {"FYP-I": 45, "FYP-II": 55}
    panel = comp(d, "FYP-I Panel Evaluation")
    assert panel["rubric"]["total_marks"] == 100 and len(panel["rubric"]["criteria"]) == 6
    assert comp(d, "FYP-I Supervisor Mark")["rubric"] is None


def test_locked_scheme_is_read_only(client, coord):
    sid = by(client.get("/coordinator/schemes", headers=coord).json(), "version_no", 2)["scheme_id"]
    body = dict(component_name="Extra", phase="FYP-I", raw_max=10, weight=1)
    assert client.post(f"/coordinator/schemes/{sid}/components", json=body, headers=coord).status_code == 409
    d = client.get(f"/coordinator/schemes/{sid}", headers=coord).json()
    cid = d["components"][0]["component_id"]
    assert client.put(f"/coordinator/components/{cid}", json=body, headers=coord).status_code == 409
    assert client.delete(f"/coordinator/components/{cid}", headers=coord).status_code == 409
    assert client.delete(f"/coordinator/components/{cid}/rubric", headers=coord).status_code == 409
    assert client.delete(f"/coordinator/schemes/{sid}", headers=coord).status_code == 409


def test_batch_with_results_keeps_its_scheme(client, coord):
    f23 = by(client.get("/coordinator/batches", headers=coord).json(), "batch_name", "Fall 23")
    r = client.patch(f"/coordinator/batches/{f23['batch_id']}", json={"scheme_id": None}, headers=coord)
    assert r.status_code == 409
    # status changes are still allowed
    r = client.patch(f"/coordinator/batches/{f23['batch_id']}", json={"status": "Active"}, headers=coord)
    assert r.status_code == 200


# ---------------------------------------------------------------- batches
def test_batch_create_update_rules(client, coord):
    r = client.post("/coordinator/batches", json={"batch_name": "PYTEST batch A"}, headers=coord)
    assert r.status_code == 201 and r.json()["status"] == "Upcoming" and r.json()["scheme_id"] is None
    bid = r.json()["batch_id"]
    assert client.post("/coordinator/batches", json={"batch_name": "PYTEST batch A"}, headers=coord).status_code == 409
    assert client.post("/coordinator/batches", json={"batch_name": "PYTEST x", "status": "Nope"}, headers=coord).status_code == 422
    assert client.patch(f"/coordinator/batches/{bid}", json={"status": "Active"}, headers=coord).json()["status"] == "Active"
    assert client.patch(f"/coordinator/batches/{bid}", json={"batch_name": "Fall 23"}, headers=coord).status_code == 409
    assert client.patch(f"/coordinator/batches/{bid}", json={"batch_name": "PYTEST batch B"}, headers=coord).json()["batch_name"] == "PYTEST batch B"
    assert client.patch("/coordinator/batches/9999", json={"status": "Active"}, headers=coord).status_code == 404
    assert client.post("/coordinator/batches", json={"batch_name": "PYTEST y", "scheme_id": 9999}, headers=coord).status_code == 404


# ---------------------------------------------------------------- full scheme life cycle
def test_scheme_version_lifecycle(client, coord):
    base = by(client.get("/coordinator/schemes", headers=coord).json(), "version_no", 2)

    # new version = deep copy, unlocked
    r = client.post("/coordinator/schemes", json={"copy_from_id": base["scheme_id"]}, headers=coord)
    assert r.status_code == 201, r.text
    d = r.json()
    sid = d["scheme_id"]
    assert d["version_no"] == 3 and d["scheme_name"] == "FYP Marking Scheme"
    assert not d["locked"] and d["complete"] and d["total_weight"] == 100
    assert comp(d, "FYP-II Panel Evaluation")["rubric"]["total_marks"] == 100
    assert client.get("/coordinator/schemes", headers=coord).json()[2]["state"] == "Ready"

    # weights: cannot exceed 100, can go below (becomes a draft)
    c1 = comp(d, "FYP-I Panel Evaluation")
    edit = dict(component_name=c1["component_name"], phase="FYP-I", raw_max=100, weight=30)
    r = client.put(f"/coordinator/components/{c1['component_id']}", json=edit, headers=coord)
    assert r.status_code == 400 and "at most 27" in r.json()["detail"]
    edit["weight"] = 20
    d = client.put(f"/coordinator/components/{c1['component_id']}", json=edit, headers=coord).json()
    assert d["total_weight"] == 93 and not d["complete"]
    assert d["phase_weights"]["FYP-I"] == 38 and "93" in d["problems"][0]
    assert client.get("/coordinator/schemes", headers=coord).json()[2]["state"] == "Draft"

    # a draft scheme cannot be given to a batch
    b = client.post("/coordinator/batches", json={"batch_name": "PYTEST batch C"}, headers=coord).json()
    r = client.patch(f"/coordinator/batches/{b['batch_id']}", json={"scheme_id": sid}, headers=coord)
    assert r.status_code == 400 and "not complete" in r.json()["detail"]

    # add a component to fill the gap
    r = client.post(f"/coordinator/schemes/{sid}/components", headers=coord,
                    json=dict(component_name="FYP-I Poster", phase="FYP-I", raw_max=20, weight=7))
    assert r.status_code == 201 and r.json()["complete"] and r.json()["total_weight"] == 100
    poster = comp(r.json(), "FYP-I Poster")
    # validation
    bad = dict(component_name="X1", phase="FYP-III", raw_max=10, weight=1)
    assert client.post(f"/coordinator/schemes/{sid}/components", json=bad, headers=coord).status_code == 422
    bad = dict(component_name="X1", phase="FYP-I", raw_max=0, weight=1)
    assert client.post(f"/coordinator/schemes/{sid}/components", json=bad, headers=coord).status_code == 422

    # rubric: must add up to the component's max marks
    crit = [dict(criterion_name="Design", max_marks=12, band_descriptors="Excellent: ..."),
            dict(criterion_name="Clarity", max_marks=7)]
    r = client.put(f"/coordinator/components/{poster['component_id']}/rubric", headers=coord,
                   json=dict(rubric_name="Poster rubric", criteria=crit))
    assert r.status_code == 400 and "19" in r.json()["detail"] and "20" in r.json()["detail"]
    crit[1]["max_marks"] = 8
    r = client.put(f"/coordinator/components/{poster['component_id']}/rubric", headers=coord,
                   json=dict(rubric_name="Poster rubric", criteria=crit))
    assert r.status_code == 200
    rub = comp(r.json(), "FYP-I Poster")["rubric"]
    assert rub["total_marks"] == 20 and [k["criterion_name"] for k in rub["criteria"]] == ["Design", "Clarity"]
    # replacing keeps exactly one rubric
    crit2 = [dict(criterion_name="Everything", max_marks=20)]
    r = client.put(f"/coordinator/components/{poster['component_id']}/rubric", headers=coord,
                   json=dict(rubric_name="Poster rubric v2", criteria=crit2))
    assert comp(r.json(), "FYP-I Poster")["rubric"]["rubric_name"] == "Poster rubric v2"
    assert len(comp(r.json(), "FYP-I Poster")["rubric"]["criteria"]) == 1

    # changing max marks after a rubric exists is flagged as a problem, not silently accepted
    r = client.put(f"/coordinator/components/{poster['component_id']}", headers=coord,
                   json=dict(component_name="FYP-I Poster", phase="FYP-I", raw_max=25, weight=7)).json()
    assert not r["complete"] and "rubric total" in r["problems"][0]
    client.delete(f"/coordinator/components/{poster['component_id']}/rubric", headers=coord)

    # now complete: can be assigned, then it is "in use"
    r = client.patch(f"/coordinator/batches/{b['batch_id']}", json={"scheme_id": sid}, headers=coord)
    assert r.status_code == 200 and r.json()["scheme_label"] == "FYP Marking Scheme v3"
    assert client.get(f"/coordinator/schemes/{sid}", headers=coord).json()["batches"] == ["PYTEST batch C"]
    assert client.delete(f"/coordinator/schemes/{sid}", headers=coord).status_code == 409   # used by a batch

    # unassign, remove a component, delete the scheme
    client.patch(f"/coordinator/batches/{b['batch_id']}", json={"scheme_id": None}, headers=coord)
    d = client.delete(f"/coordinator/components/{poster['component_id']}", headers=coord).json()
    assert len(d["components"]) == 4
    assert client.delete(f"/coordinator/schemes/{sid}", headers=coord).status_code == 200
    assert client.get(f"/coordinator/schemes/{sid}", headers=coord).status_code == 404


def test_brand_new_scheme_and_name_versions(client, coord):
    r = client.post("/coordinator/schemes", json={"scheme_name": "PYTEST Scheme"}, headers=coord)
    assert r.status_code == 201 and r.json()["version_no"] == 1 and r.json()["components"] == []
    assert not r.json()["complete"] and len(r.json()["problems"]) == 3
    r2 = client.post("/coordinator/schemes", json={"scheme_name": "PYTEST Scheme"}, headers=coord)
    assert r2.json()["version_no"] == 2
    assert client.post("/coordinator/schemes", json={}, headers=coord).status_code == 422
    assert client.post("/coordinator/schemes", json={"copy_from_id": 9999}, headers=coord).status_code == 404
    for s in (r.json(), r2.json()):
        assert client.delete(f"/coordinator/schemes/{s['scheme_id']}", headers=coord).status_code == 200


def test_fall24_can_switch_schemes_until_it_has_results(client, coord):
    batches = client.get("/coordinator/batches", headers=coord).json()
    f24 = by(batches, "batch_name", "Fall 24")
    s1 = by(client.get("/coordinator/schemes", headers=coord).json(), "version_no", 1)["scheme_id"]
    r = client.patch(f"/coordinator/batches/{f24['batch_id']}", json={"scheme_id": s1}, headers=coord)
    assert r.status_code == 200 and r.json()["scheme_label"] == "FYP Marking Scheme v1"
    client.patch(f"/coordinator/batches/{f24['batch_id']}", json={"scheme_id": f24["scheme_id"]}, headers=coord)
