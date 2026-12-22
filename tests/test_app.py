import json, tempfile, threading, unittest, sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import build_opener, HTTPCookieProcessor, Request
from urllib.error import HTTPError
from http.cookiejar import CookieJar
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from unittest.mock import patch

IID="a"*32
class FakeJellyfin(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def reply(self,value,status=200):
        data=json.dumps(value).encode(); self.send_response(status); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        if self.path=="/Users/AuthenticateByName":
            v=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if v["Pw"]!="secret": return self.reply({},401)
            self.reply({"AccessToken":"test","User":{"Id":"u1","Name":v["Username"],"Policy":{"IsAdministrator":v["Username"]=="admin"}}})
        elif self.path=="/Library/Refresh": self.reply({},204)
        else:self.reply({},204)
    def do_GET(self):
        if self.path.startswith("/Items?"): self.reply({"Items":[{"Id":IID,"Name":"Example Film","Type":"Movie"}]})
        elif self.path.startswith("/Items/"+IID): self.reply({"Id":IID,"Name":"Example Film","Type":"Movie"})
        elif self.path.startswith("/UserItems/Resume"): self.reply({"Items":[]})
        else: self.reply({},404)

class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        app.MEDIA=Path(cls.temp.name)/"media"; app.STATE=Path(cls.temp.name)/"state"; app.init()
        cls.mock=ThreadingHTTPServer(("127.0.0.1",0),FakeJellyfin)
        threading.Thread(target=cls.mock.serve_forever,daemon=True).start()
        app.BASE=f"http://127.0.0.1:{cls.mock.server_port}"
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),app.Handler)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.mock.shutdown();cls.mock.server_close();cls.temp.cleanup()
    def setUp(self): self.client=build_opener(HTTPCookieProcessor(CookieJar()))
    def req(self,path,data=None):
        headers={} if data is None else {"Content-Type":"application/json"}
        with self.client.open(Request(self.url+path,data=None if data is None else json.dumps(data).encode(),headers=headers)) as r:
            return json.loads(r.read())
    def login(self,name="admin"): self.req("/api/login",{"username":name,"password":"secret"})
    def test_login_and_library(self):
        with self.assertRaises(HTTPError) as e: self.req("/api/items")
        self.assertEqual(e.exception.code,401)
        self.login()
        self.assertTrue(self.req("/api/me")["admin"])
        self.assertEqual(self.req("/api/items")["Items"][0]["Name"],"Example Film")
        self.assertEqual(self.req("/api/item/"+IID)["Id"],IID)
        self.assertTrue(self.req("/api/refresh",{})["ok"])
        self.req("/api/logout",{})
        with self.assertRaises(HTTPError):self.req("/api/me")
    def test_job_permissions_and_validation(self):
        self.login("viewer")
        with self.assertRaises(HTTPError) as e:self.req("/api/jobs")
        self.assertEqual(e.exception.code,403)
        self.login()
        data={"source":"archive","id":"sample_film","title":"Sample","category":"movies","authorized":False}
        with self.assertRaises(HTTPError) as e:self.req("/api/jobs",data)
        self.assertEqual(e.exception.code,400)
        data["authorized"]=True
        job=self.req("/api/jobs",data)
        self.assertIn(job["id"],[r["id"] for r in self.req("/api/jobs")])
        data["id"]="../evil"
        with self.assertRaises(HTTPError):self.req("/api/jobs",data)
    def test_integrations_admin_only(self):
        self.login("viewer")
        for endpoint in ("/api/services","/api/arr-queue","/api/seasons?id=12","/api/discover?source=seerr&q=movie"):
            with self.assertRaises(HTTPError) as e:self.req(endpoint)
            self.assertEqual(e.exception.code,403)
        self.login()
        with patch.object(app,"service_api",return_value={"apiKey":"demo"}):
            self.assertTrue(self.req("/api/integration",{"service":"seerr","key":"test-key"})["ok"])
        self.assertEqual(app.settings()["seerr"],"test-key")
        self.assertEqual((app.STATE/"integrations.json").stat().st_mode & 0o777,0o600)
        self.assertTrue(self.req("/api/integration",{"service":"seerr","key":""})["ok"])
        self.assertNotIn("seerr",app.settings())
    def test_seerr_requests_and_discovery(self):
        self.login()
        with patch.object(app,"service_api",return_value={"results":[{"id":42,"mediaType":"movie","title":"Demo","posterPath":"/p.jpg"},{"id":12,"mediaType":"person"}]}) as mock:
            result=self.req("/api/discover?source=seerr&q=demo")
            self.assertEqual(len(result),1);self.assertEqual(result[0]["title"],"Demo")
            self.assertEqual(result[0]["image"],"/api/tmdb-image/p.jpg")
            mock.assert_called_with("seerr","/api/v1/search",{"query":"demo","page":1})
        with patch.object(app,"service_api",return_value={"id":1,"status":2}) as mock:
            with self.assertRaises(HTTPError):self.req("/api/request",{"mediaType":"movie","id":42})
            with self.assertRaises(HTTPError):self.req("/api/request",{"mediaType":"tv","id":42,"seasons":[],"authorized":True})
            self.assertEqual(self.req("/api/request",{"mediaType":"tv","id":42,"seasons":[2,1,1],"authorized":True})["id"],1)
            mock.assert_called_with("seerr","/api/v1/request",data={"mediaType":"tv","mediaId":42,"seasons":[1,2]})
    def test_combined_queue(self):
        self.login()
        app.set_key("sonarr","test-key");app.set_key("radarr","test-key")
        try:
            with patch.object(app,"service_api",return_value={"records":[{"id":1,"title":"Demo","size":100,"sizeleft":40,"status":"downloading"}]}):
                r=self.req("/api/arr-queue")
                self.assertEqual([n["service"] for n in r],["sonarr","radarr"])
                self.assertEqual(r[0]["items"][0]["left"],40)
        finally:
            app.set_key("sonarr","");app.set_key("radarr","")
    def test_naming(self):
        folder,stem=app.media_folder("tv","Example Show",1,2)
        self.assertEqual(folder.name,"Season 01");self.assertEqual(stem,"Example Show S01E02")
        with self.assertRaises(app.Invalid):app.media_folder("tv","Example",1,0)
        self.assertNotIn("..",app.clean("../"))
    def test_static(self):
        with self.client.open(self.url+"/") as r:self.assertIn(b"HomeFlix",r.read())
        self.assertTrue(self.req("/health")["ok"])
if __name__=="__main__": unittest.main()
