from logic import primary_egg_order
def test(run,kit):
    egg='Gab7c8b3d'
    tofu='G5c96ee78'
    assert primary_egg_order(egg,{egg},False,egg)
    assert not primary_egg_order(egg,{egg},True,egg)
    assert not primary_egg_order(tofu,{tofu},False,egg)
    assert not primary_egg_order(egg,set(),False,egg)
