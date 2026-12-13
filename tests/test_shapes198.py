"""Set ARROW_GAME_ROOT to the matching game repo and use a disposable database."""
import json, os, secrets, subprocess, unittest
from fastapi.testclient import TestClient
from main import app

@unittest.skipUnless(os.environ.get('ARROW_GAME_ROOT'), 'Requires game generator and Node')
class ShapePractice(unittest.TestCase):
    def test_legendary_only_in_battle_ai(self):
        token=secrets.token_hex(32)
        with TestClient(app) as c:
            self.assertEqual(c.post('/account/guest',json=dict(token=token)).status_code,200)
            script="""global.window=global;require('./js/catalog198');require('./js/shapes198');
            for(let i=0;i<2000;i+=100){
              const {w,h,paths}=Shapes198.board(i);
              console.log(JSON.stringify({w,h,paths}));
            }"""
            boards=subprocess.check_output(['node','-e',script],cwd=os.environ['ARROW_GAME_ROOT']).splitlines()
            self.assertEqual(len(boards),20)
            for line in boards:
                board=json.loads(line)
                data=dict(token=token,mode='Battle AI',hero=2,board=board)
                self.assertIn('ticket',c.post('/practice189',json=data).json())
                self.assertEqual(c.post('/practice189',json=dict(data,mode='Unranked')).status_code,422)
                board['paths'].reverse()
                self.assertEqual(c.post('/practice189',json=data).status_code,422)
