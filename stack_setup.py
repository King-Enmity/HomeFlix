"""Create missing integration resources without replacing existing connections."""
from copy import deepcopy
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar
import json

ROOTS={"sonarr":"/data/media/tv","radarr":"/data/media/movies"}
CATEGORIES={"sonarr":"tv","radarr":"movies"}
DOWNLOAD="/data/downloads"
INCOMPLETE=DOWNLOAD+"/incomplete"

class SetupError(Exception): pass

def fields(resource):
    return {f.get("name"):f.get("value") for f in resource.get("fields",[])}

def schema_payload(schemas, implementation, values, **extra):
    found=next((x for x in schemas if str(x.get("implementation","")).lower()==implementation.lower()),None)
    if not found: raise SetupError("Required implementation not available in service schema.")
    item=deepcopy(found)
    fmap={x.get("name"):x for x in item.get("fields",[])}
    if not all(k in fmap for k in values): raise SetupError("Service schema differs from expected fields; configure manually.")
    for k,v in values.items(): fmap[k]["value"]=v
    item.pop("id",None)
    item.update(extra)
    return item

class Qbit:
    def __init__(self, port, username, password):
        self.base=f"http://qbittorrent:{port}"
        self.opener=build_opener(HTTPCookieProcessor(CookieJar()))
        if self.call("auth/login",{"username":username,"password":password}).strip()!=b"Ok.":
            raise SetupError("qBittorrent login rejected.")
    def call(self,path,data=None):
        req=Request(self.base+"/api/v2/"+path,data=None if data is None else urlencode(data).encode(),
                    headers={"Referer":self.base+"/","Origin":self.base})
        with self.opener.open(req,timeout=15) as r: return r.read(8*1024*1024)
    def get(self,path): return json.loads(self.call(path))
    def set_paths(self):
        prefs=self.get("app/preferences")
        categories=self.get("torrents/categories")
        # Changing global paths or existing category locations with active/old torrents
        # can move files; leave them alone and ask the user to review.
        torrents=self.get("torrents/info")
        if torrents:
            exact=prefs.get("save_path","").rstrip("/")==DOWNLOAD and prefs.get("temp_path_enabled") and prefs.get("temp_path","").rstrip("/")==INCOMPLETE and all(categories.get(cat,{}).get("savePath","").rstrip("/")==DOWNLOAD+"/"+cat for cat in CATEGORIES.values())
            return ("ok","Existing folders already match; downloads left unchanged.") if exact else ("review","Existing torrents detected; download paths left unchanged.")
        if any(cat in categories and categories[cat].get("savePath","").rstrip("/") != DOWNLOAD+"/"+cat for cat in CATEGORIES.values()):
            return "review","Existing categories use different paths; left unchanged."
        self.call("app/setPreferences",{"json":json.dumps({"save_path":DOWNLOAD,"temp_path_enabled":True,"temp_path":INCOMPLETE})})
        for cat in CATEGORIES.values():
            if cat not in categories:self.call("torrents/createCategory",{"category":cat,"savePath":DOWNLOAD+"/"+cat})
        current=self.get("app/preferences"); cats=self.get("torrents/categories")
        if current.get("save_path","").rstrip("/")!=DOWNLOAD or not current.get("temp_path_enabled") or current.get("temp_path","").rstrip("/")!=INCOMPLETE or any(cats.get(cat,{}).get("savePath","").rstrip("/")!=DOWNLOAD+"/"+cat for cat in CATEGORIES.values()):
            raise SetupError("qBittorrent did not report the expected paths.")
        return "ok","Download paths and categories configured."

def root(api,name):
    path=ROOTS[name]; endpoint="/api/v3/rootfolder"
    existing=api(name,endpoint)
    if any(str(x.get("path","")).rstrip("/")==path for x in existing): return "ok","Root already configured."
    api(name,endpoint,data={"path":path})
    if not any(str(x.get("path","")).rstrip("/")==path for x in api(name,endpoint)):raise SetupError("Root was not confirmed.")
    return "ok","Created "+path

def client(api,name,port,user,password):
    endpoint="/api/v3/downloadclient"; category=CATEGORIES[name]
    existing=[x for x in api(name,endpoint) if str(x.get("implementation","")).lower()=="qbittorrent"]
    catfield="tvCategory" if name=="sonarr" else "movieCategory"
    if existing:
        if any(fields(x).get("host")=="qbittorrent" and str(fields(x).get("port"))==str(port) and fields(x).get(catfield)==category and x.get("enable") for x in existing):return "ok","Existing matching client preserved."
        return "review","Existing qBittorrent client differs; left unchanged."
    values={"host":"qbittorrent","port":port,"username":user,"password":password,catfield:category}
    payload=schema_payload(api(name,endpoint+"/schema"),"QBittorrent",values,name="HomeFlix qBittorrent",enable=True,priority=1)
    api(name,endpoint,data=payload)
    return "ok","Added qBittorrent client."

def prowlarr(api,keys,name):
    endpoint="/api/v1/applications"; url=f"http://{name}:{8989 if name=='sonarr' else 7878}"
    existing=[x for x in api("prowlarr",endpoint) if str(x.get("implementation","")).lower()==name]
    if existing:
        if any(str(fields(x).get("baseUrl","")).rstrip("/")==url for x in existing):return "ok","Matching application already exists."
        return "review","Existing application differs; left unchanged."
    payload=schema_payload(api("prowlarr",endpoint+"/schema"),name,{"prowlarrUrl":"http://prowlarr:9696","baseUrl":url,"apiKey":keys[name]},name="HomeFlix "+name.title(),syncLevel="addOnly")
    api("prowlarr",endpoint,data=payload)
    return "ok","Application added."

def profiles(api,name):
    return [{"id":x["id"],"name":str(x["name"])} for x in api(name,"/api/v3/qualityprofile") if type(x.get("id")) is int and x.get("name")]

def seerr(api,keys,name,profile_id):
    endpoint="/api/v1/settings/"+name; existing=api("seerr",endpoint)
    if existing:
        if any(x.get("hostname")==name and x.get("activeDirectory","").rstrip("/")==ROOTS[name] and x.get("isDefault") for x in existing):return "ok","Existing default service preserved."
        return "review","Existing Seerr service differs; left unchanged."
    profile=next((x for x in profiles(api,name) if x["id"]==profile_id),None)
    if not profile: raise SetupError("Select a valid quality profile.")
    payload={"name":"HomeFlix "+name.title(),"hostname":name,"port":8989 if name=="sonarr" else 7878,
         "apiKey":keys[name],"useSsl":False,"baseUrl":"","activeProfileId":profile["id"],
         "activeProfileName":profile["name"],"activeDirectory":ROOTS[name],"is4k":False,"isDefault":True,
         "syncEnabled":True,"preventSearch":False}
    if name=="sonarr":payload["enableSeasonFolders"]=True
    else:payload["minimumAvailability"]="released"
    api("seerr",endpoint,data=payload)
    return "ok","Added default "+name.title()+" service."

def bazarr(keys,token,open_url):
    url="http://bazarr:6767/api/system/settings";headers={"X-API-KEY":token}
    with open_url(url,headers,timeout=15) as r: cfg=json.loads(r.read(4*1024*1024))
    general=cfg.get("general")
    if not isinstance(general,dict):raise SetupError("Bazarr settings format differs; configure manually.")
    data={}
    for name in ROOTS:
        if general.get("use_"+name):continue
        old=cfg.get(name,{})
        if old.get("apikey") and old.get("ip") not in (name,"127.0.0.1","localhost",None,""):return "review","Existing Bazarr service settings found; left unchanged."
        data.update({"settings-general-use_"+name:"true",f"settings-{name}-ip":name,f"settings-{name}-port":str(8989 if name=="sonarr" else 7878),f"settings-{name}-apikey":keys[name],f"settings-{name}-ssl":"false",f"settings-{name}-base_url":""})
    if not data:return "ok","Existing enabled Bazarr connections preserved."
    with open_url(url,{**headers,"Content-Type":"application/x-www-form-urlencoded"},urlencode(data).encode(),"POST",timeout=15):pass
    return "ok","Bazarr connection settings submitted."

def configure(api,keys,port,values,open_url):
    """Only create missing resources. Status messages never include API bodies or credentials."""
    results=[]; qbit_ok=False; root_ok={}
    def step(label,fn):
        try:status,msg=fn()
        except SetupError as e:status,msg="error",str(e)
        except Exception:status,msg="error","Service rejected the operation or is unavailable. Review its native settings."
        results.append({"step":label,"status":status,"message":msg})
        return status=="ok"
    user=values.get("username",""); password=values.get("password","")
    if user and password:qbit_ok=step("qBittorrent folders",lambda:Qbit(port,user,password).set_paths())
    else:results.append({"step":"qBittorrent folders","status":"review","message":"Enter qBittorrent credentials to configure its folders."})
    for name in ROOTS:
        if name not in keys:
            results.append({"step":name.title(),"status":"review","message":"Import its API key first."});continue
        root_ok[name]=step(name.title()+" root",lambda:root(api,name))
        if qbit_ok:step(name.title()+" download client",lambda:client(api,name,port,user,password))
        else:results.append({"step":name.title()+" download client","status":"review","message":"Configure qBittorrent folders first."})
        if "prowlarr" in keys:step("Prowlarr → "+name.title(),lambda:prowlarr(api,keys,name))
        else:results.append({"step":"Prowlarr → "+name.title(),"status":"review","message":"Import Prowlarr API key first."})
        if "seerr" in keys and root_ok[name] and type(values.get(name+"Profile")) is int:
            step("Seerr → "+name.title(),lambda:seerr(api,keys,name,values[name+"Profile"]))
        else:results.append({"step":"Seerr → "+name.title(),"status":"review","message":"Complete Seerr login, import its key, add root and choose quality profile."})
    if values.get("bazarrKey") and all(n in keys for n in ROOTS):
        step("Bazarr → Sonarr/Radarr",lambda:bazarr(keys,values["bazarrKey"],open_url))
    else:results.append({"step":"Bazarr → Sonarr/Radarr","status":"review","message":"Optional: supply Bazarr API key after enabling authentication."})
    return results
