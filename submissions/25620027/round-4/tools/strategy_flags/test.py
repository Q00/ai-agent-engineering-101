from pathlib import Path
from unittest.mock import patch
from logic import resolve, enabled, MARKERS

def test(run,kit):
    root = Path('state')
    flag = 'price_follow_107'
    fingerprint = {MARKERS[flag][0]:'111'}
    with patch('logic.markers',return_value=fingerprint):
        with patch('logic.load',return_value=({},'absent')):
            assert resolve(root,flag) == (True,'absent')
        with patch('logic.load',return_value=({flag:{'on':False,'marker_sha256':fingerprint}},'loaded')):
            assert resolve(root,flag) == (False,'ledger') and not enabled(root,flag)
        with patch('logic.load',return_value=({flag:{'on':False,'marker_sha256':{}}},'loaded')):
            assert resolve(root,flag) == (True,'marker_diverged')
    locked='rice_requote_116'
    marks={MARKERS[locked][0]:'111',MARKERS[locked][1]:None}
    with patch('logic.markers',return_value=marks):
        with patch('logic.load',return_value=({locked:{'on':True,'locked':True,'marker_sha256':marks}},'loaded')):
            assert resolve(root,locked)==(True,'ledger')
            assert resolve(root,locked,MARKERS[locked][1])==(False,'ledger')
        with patch('logic.load',return_value=({locked:{'on':False,'locked':True,'marker_sha256':marks}},'loaded')):
            assert resolve(root,locked)==(True,'locked_diverged')
