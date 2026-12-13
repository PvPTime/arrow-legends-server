import secrets, unittest
from fastapi.testclient import TestClient
from main import app
from ranked_play import legends_board

class LegendsPractice(unittest.TestCase):
    def test_known_and_modified(self):
        token = secrets.token_hex(32)
        with TestClient(app) as client:
            assert client.post('/account/guest', json=dict(token=token)).status_code == 200
            board, _ = legends_board(123)
            body = dict(token=token, mode='Battle AI', hero=3, board=board)
            self.assertIn('ticket', client.post('/practice189', json=body).json())
            board['paths'].reverse()
            self.assertEqual(client.post('/practice189', json=body).status_code, 422)
