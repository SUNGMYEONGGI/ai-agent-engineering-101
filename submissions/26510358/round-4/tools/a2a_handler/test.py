def test(run, kit):
    assert run({'text':'계란 B등급'}, kit) == {'defer': True}
