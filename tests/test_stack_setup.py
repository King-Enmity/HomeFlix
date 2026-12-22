import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import stack_setup as ss
class StackSetup(unittest.TestCase):
    def test_schema_and_existing_resources(self):
        schema=[{"implementation":"QBittorrent","fields":[{"name":x,"value":None} for x in ("host","port","username","password","tvCategory")]}]
        records=[]
        def api(name,path, data=None):
            if path.endswith("/schema"):return schema
            if data is not None:records.append(data);return data
            return records
        self.assertEqual(ss.client(api,"sonarr",8081,"user","test-password")[0],"ok")
        self.assertEqual(ss.fields(records[0])["tvCategory"],"tv")
        self.assertEqual(ss.client(api,"sonarr",8081,"user","new-password")[0],"ok")
        self.assertEqual(len(records),1)
        self.assertEqual(ss.client(api,"sonarr",9999,"user","new-password")[0],"review")
        self.assertEqual(len(records),1)
        with self.assertRaises(ss.SetupError):ss.schema_payload(schema,"QBittorrent",{"unexpected":"x"})
    def test_root_prowlarr_seerr(self):
        db={}
        def api(name,path,data=None):
            key=(name,path)
            if path.endswith("qualityprofile"):return [{"id":1,"name":"HD"}]
            if path.endswith("/schema"):return [{"implementation":"Sonarr","fields":[{"name":x,"value":""} for x in ("prowlarrUrl","baseUrl","apiKey")]}]
            if data is not None:db.setdefault(key,[]).append(data);return data
            return db.get(key,[])
        keys={"sonarr":"fake"}
        self.assertEqual(ss.root(api,"sonarr")[0],"ok");ss.root(api,"sonarr")
        self.assertEqual(len(db[("sonarr","/api/v3/rootfolder")]),1)
        self.assertEqual(ss.prowlarr(api,keys,"sonarr")[0],"ok");ss.prowlarr(api,keys,"sonarr")
        self.assertEqual(ss.fields(db[("prowlarr","/api/v1/applications")][0])["baseUrl"],"http://sonarr:8989")
        self.assertEqual(ss.seerr(api,keys,"sonarr",1)[0],"ok");ss.seerr(api,keys,"sonarr",1)
        self.assertEqual(len(db[("seerr","/api/v1/settings/sonarr")]),1)
        self.assertEqual(db[("seerr","/api/v1/settings/sonarr")][0]["activeDirectory"],"/data/media/tv")
    def test_partial_failure_does_not_leak_credentials(self):
        def api(*a,**k):raise RuntimeError("fake password or api key")
        with patch.object(ss,"Qbit",side_effect=RuntimeError("fake password or api key")):
            r=ss.configure(api,{"sonarr":"fake"},8081,{"username":"user","password":"fake password"},None)
        self.assertTrue(any(x["status"]=="error" for x in r))
        self.assertNotIn("fake password",str(r))
    def test_existing_torrents_not_moved(self):
        q=ss.Qbit.__new__(ss.Qbit)
        q.get=lambda p: {"torrents/info":[{"name":"existing"}],"app/preferences":{},"torrents/categories":{}}[p]
        q.call=lambda *a: self.fail("Must not modify existing torrents")
        self.assertEqual(q.set_paths()[0],"review")
if __name__=="__main__":unittest.main()
