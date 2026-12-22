import contextlib, io, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app, import_keys

class KeyImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"config"
        self.state=Path(self.temp.name)/"state"; self.state.mkdir()
        self.patch=patch.object(app,"STATE",self.state);self.patch.start();self.addCleanup(self.patch.stop)
        self.keys={n:"fake-test-"+n for n in import_keys.SERVICES}
        for name,key in self.keys.items():
            service_dir=self.root/name;service_dir.mkdir(parents=True)
            if name=="seerr":
                (service_dir/"settings.json").write_text(json.dumps({"main":{"apiKey":key}}))
            else:
                (service_dir/"config.xml").write_text("<Config><ApiKey>"+key+"</ApiKey></Config>")
    def mock_api(self,name,path,*,key):
        self.assertEqual(key,self.keys[name])
        return {"apiKey":key} if name=="seerr" else {"appName":name,"version":"1.0"}
    def test_all_keys_verified_and_saved_without_outputting_secret(self):
        output=io.StringIO()
        with patch.object(app,"service_api",side_effect=self.mock_api),contextlib.redirect_stdout(output):
            self.assertEqual(import_keys.run(self.root),0)
        self.assertEqual(app.settings(),self.keys)
        for key in self.keys.values():self.assertNotIn(key,output.getvalue())
        self.assertIn("Imported 4 of 4 API keys",output.getvalue())
        self.assertEqual((self.state/"integrations.json").stat().st_mode & 0o777,0o600)
    def test_partial_import_preserves_existing_key(self):
        app.set_key("seerr","existing-test-key")
        (self.root/"seerr/settings.json").unlink()
        def unreliable(name,path,*,key):
            if name=="radarr":raise RuntimeError("secret should not print "+key)
            return self.mock_api(name,path,key=key)
        output=io.StringIO()
        with patch.object(app,"service_api",side_effect=unreliable),contextlib.redirect_stdout(output):
            self.assertEqual(import_keys.run(self.root),2)
        self.assertEqual(app.settings(),{"seerr":"existing-test-key","sonarr":self.keys["sonarr"],"prowlarr":self.keys["prowlarr"]})
        self.assertNotIn(self.keys["radarr"],output.getvalue())
        self.assertNotIn("existing-test-key",output.getvalue())
    def test_reject_invalid_response_and_malformed_file(self):
        (self.root/"sonarr/config.xml").write_text("<broken")
        with patch.object(app,"service_api",return_value={"ok":True}):
            self.assertIsNone(import_keys.verify("sonarr",self.root)[1])
            self.assertIsNone(import_keys.verify("radarr",self.root)[1])
            self.assertIsNone(import_keys.verify("seerr",self.root)[1])
        with self.assertRaises(ValueError):import_keys.read_key("../../evil",self.root)
    def test_reimport_updates_only_verified_key(self):
        app.set_key("radarr","old-key")
        with patch.object(app,"service_api",side_effect=self.mock_api),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(import_keys.run(self.root),0)
            self.assertEqual(import_keys.run(self.root),0)
        self.assertEqual(app.settings()["radarr"],self.keys["radarr"])

if __name__=="__main__":unittest.main()
