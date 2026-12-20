"""Local policy test: no remote payments or production records."""
import os,unittest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from test_security272 import Beta
import play273 as p

class Channel(unittest.TestCase):
    def test_origin_and_checkout(self):
        with patch.dict(os.environ,{'HOTEM_PLAY_ORIGIN':'https://hotem-beta.example.com'}):
            app=FastAPI()
            app.add_middleware(p.PlayChannelMiddleware)
            app.add_middleware(CORSMiddleware,allow_origins=p.origins(),allow_methods=['POST'],allow_headers=['Content-Type'])
            @app.post('/market187/checkout')
            @app.post('/vip268/checkout')
            @app.post('/vip268/portal')
            @app.post('/market187/stripe-webhook')
            @app.post('/security272/status')
            def handler():return {'play':p.PLAY_CONTEXT.get()}
            c=TestClient(app)
            play={'Origin':p.play_origin()};web={'Origin':p.WEB_ORIGIN}
            for path in ['/market187/checkout','/vip268/checkout','/vip268/portal']:
                self.assertEqual(c.post(path,headers=play).status_code,403)
                self.assertEqual(c.post(path,headers=web).json(),{'play':False})
            r=c.post('/security272/status',headers=play)
            self.assertEqual(r.json(),{'play':True})
            self.assertEqual(r.headers['access-control-allow-origin'],p.play_origin())
            self.assertEqual(c.post('/security272/status',headers=web).json(),{'play':False})
            self.assertEqual(c.post('/market187/stripe-webhook').status_code,200)
            self.assertFalse(p.PLAY_CONTEXT.get())
    def test_invalid_origins(self):
        for value in ['',p.WEB_ORIGIN,'https://example.com/','*','http://example.com','https://example.com:443']:
            with patch.dict(os.environ,{'HOTEM_PLAY_ORIGIN':value}):
                self.assertEqual(p.origins(),[p.WEB_ORIGIN])

class PlayBeta(Beta):
    def test_play_origin_requires_invitation(self):
        import security272 as sec
        self.assertTrue(sec.play_allowed(self.db,8))
        marker=p.PLAY_CONTEXT.set(True)
        try:
            self.assertFalse(sec.play_allowed(self.db,8))
            self.assertTrue(sec.play_allowed(self.db,6))
        finally:p.PLAY_CONTEXT.reset(marker)
        self.assertEqual(self.post('tester',{'player':'7','enabled':True,'expected_revision':0}).status_code,200)
        marker=p.PLAY_CONTEXT.set(True)
        try:self.assertTrue(sec.play_allowed(self.db,7))
        finally:p.PLAY_CONTEXT.reset(marker)
        self.assertTrue(sec.play_allowed(self.db,8))

if __name__=='__main__':unittest.main()
