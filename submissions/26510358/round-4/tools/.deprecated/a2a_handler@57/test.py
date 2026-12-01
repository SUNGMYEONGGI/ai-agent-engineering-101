def test(run, kit):
    # EDIT REQUEST: preserve existing tests; add B versus C stocked egg regression asserting B checkout.
    assert run({}, kit).get('ok') is False
