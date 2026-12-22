"""HomeFlix: local, Jellyfin-backed video library and acquisition queue."""
import os, re, json, time, secrets, sqlite3, threading, subprocess, shutil, tempfile, socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
try:
    import fcntl
except ImportError:  # Host-side unit tests on Windows only; Docker runs Linux.
    fcntl = None
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, urlencode, quote, parse_qs
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from http.cookies import SimpleCookie
import stack_setup

BASE = os.getenv("JELLYFIN_URL", "http://localhost:8096").rstrip("/")
PORT = int(os.getenv("JELLYFIN_PORT", "8096"))
MEDIA = Path(os.getenv("MEDIA_PATH", "/media"))
STATE = Path(os.getenv("STATE_PATH", "/state"))
YT_KEY = os.getenv("YOUTUBE_API_KEY", "")
YT_ENABLED = os.getenv("ENABLE_YOUTUBE_DOWNLOADS", "").lower() == "true"
CAP = int(os.getenv("MAX_DOWNLOAD_BYTES", "5368709120"))
STATIC = Path(__file__).parent / "static"
SERVICES = {
    "jellyfin": ("Jellyfin", "Media engine", 8096, "/System/Info/Public"),
    "seerr": ("Seerr", "Discover and request", 5055, "/api/v1/settings/main"),
    "sonarr": ("Sonarr", "TV automation", 8989, "/api/v3/system/status"),
    "radarr": ("Radarr", "Movie automation", 7878, "/api/v3/system/status"),
    "prowlarr": ("Prowlarr", "Indexer management", 9696, "/api/v1/system/status"),
    "bazarr": ("Bazarr", "Subtitles", 6767, None),
    "qbittorrent": ("qBittorrent", "Download client", int(os.getenv("QBITTORRENT_PORT","8081")), None),
}
KEY_SERVICES = {"seerr","sonarr","radarr","prowlarr"}
HOST_STORAGE_ENABLED = os.getenv("HOST_STORAGE_ENABLED","false").lower() == "true"
NAS_ENABLED = os.getenv("NAS_ENABLED","false").lower() == "true"
NAS_ROOT = "/nas/media"
SETUP_STEPS = ("jellyfin","nas","qbittorrent","sonarr","radarr","prowlarr","seerr","bazarr")
LIBRARY_ROOTS = {"movies":"/data/media/movies","tvshows":"/data/media/tv","homevideos":"/data/media/videos"}
LIBRARY_NAMES = {"movies":"Movies","tvshows":"TV Shows","homevideos":"Videos"}

SETTINGS_LOCK = threading.Lock()
LIBRARY_LOCK = threading.Lock()
STACK_LOCK = threading.Lock()

SESSIONS = {}
LOCK = threading.Lock()
WAKE = threading.Event()
JID = re.compile(r"^[0-9a-fA-F-]{32,36}$")
ARCHIVE_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,149}$")
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".mpg", ".mpeg"}

class Invalid(ValueError): pass

def clean(value):
    value = re.sub(r'[^\w .()\[\]-]', '_', str(value), flags=re.UNICODE).strip(" .")
    return value[:120] or "Untitled"

def media_folder(category, title, season=None, episode=None):
    title = clean(title)
    if category == "movies":
        return MEDIA / "movies" / title, title
    if category == "videos":
        return MEDIA / "videos" / title, title
    if category == "tv":
        if type(season) is not int or type(episode) is not int or not 0 <= season <= 99 or not 1 <= episode <= 999:
            raise Invalid("TV downloads need a season (0–99) and episode (1–999).")
        return MEDIA / "tv" / title / f"Season {season:02}", f"{title} S{season:02}E{episode:02}"
    raise Invalid("Choose Movies, TV, or Videos.")

def open_url(url, headers=None, data=None, method=None, timeout=35):
    return urlopen(Request(url, headers=headers or {}, data=data, method=method), timeout=timeout)

def get_json(url, params=None, headers=None, data=None, method=None):
    if params: url += "?" + urlencode(params)
    if data is not None:
        data = json.dumps(data).encode()
        headers = {**(headers or {}), "Content-Type":"application/json"}
    with open_url(url, headers, data, method) as r:
        raw=r.read(12 * 1024 * 1024)
        return json.loads(raw) if raw else {}


def settings():
    path=STATE/"integrations.json"
    try: return json.loads(path.read_text())
    except FileNotFoundError: return {}

def validate_key(service, token):
    if service not in KEY_SERVICES: raise Invalid("Unsupported service.")
    if not isinstance(token,str) or len(token)>256 or any(ord(c)<33 or ord(c)>126 for c in token):
        raise Invalid("Invalid API key.")

@contextmanager
def integration_file_lock():
    # The importer is a separate, short-lived container sharing /state.
    # Serialize read-modify-write operations across Linux container processes.
    fd=os.open(STATE/".integrations.lock",os.O_CREAT|os.O_RDWR,0o600)
    try:
        if fcntl: fcntl.flock(fd,fcntl.LOCK_EX)
        yield
    finally:
        if fcntl: fcntl.flock(fd,fcntl.LOCK_UN)
        os.close(fd)

def store_keys(updates):
    for service,token in updates.items(): validate_key(service,token)
    if not updates: return
    with SETTINGS_LOCK, integration_file_lock():
        keys=settings()
        for service,token in updates.items():
            if token: keys[service]=token
            else: keys.pop(service,None)
        fd,name=tempfile.mkstemp(dir=STATE,prefix=".integrations-")
        try:
            with os.fdopen(fd,"w") as f:
                json.dump(keys,f)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(name,0o600)
            os.replace(name,STATE/"integrations.json")
        finally:
            if os.path.exists(name): os.unlink(name)

def set_key(service, token):
    store_keys({service:token})

def service_api(service,path,params=None,data=None,key=None):
    if service not in KEY_SERVICES: raise Invalid("Unsupported integration.")
    key=settings().get(service) if key is None else key
    if not key: raise Invalid("Connect "+SERVICES[service][0]+" in Setup first.")
    base="http://"+service+":"+str(SERVICES[service][2])
    return get_json(base+path,params,{"X-Api-Key":key},data)

def service_status(name):
    label,role,port,path=SERVICES[name]
    configured=name in settings()
    reachable=False; connected=False
    try:
        with socket.create_connection((name,port),timeout=2): reachable=True
    except OSError: pass
    if configured and name in KEY_SERVICES and reachable:
        try: service_api(name,path); connected=True
        except Exception: pass
    return {"id":name,"name":label,"role":role,"port":int(os.getenv(name.upper()+"_PORT",str(port))),
            "reachable":reachable,"configured":configured,"connected":connected,"requiresKey":name in KEY_SERVICES}

def seerr_search(query):
    result=service_api("seerr","/api/v1/search",{"query":query[:120],"page":1})
    items=[]
    for x in result.get("results",[]):
        if x.get("mediaType") not in ("movie","tv") or not isinstance(x.get("id"),int): continue
        poster=x.get("posterPath") or ""
        items.append({"id":x["id"],"title":x.get("title") or x.get("name") or "Untitled","source":"seerr",
                      "mediaType":x["mediaType"],"overview":x.get("overview",""),
                      "year":(x.get("releaseDate") or x.get("firstAirDate") or "")[:4],
                      "status":(x.get("mediaInfo") or {}).get("status"),
                      "image":"/api/tmdb-image/"+poster.lstrip("/") if re.fullmatch(r"/[A-Za-z0-9_-]+\.(?:jpg|png|webp)",poster) else ""})
    return items

def seerr_request(v):
    if v.get("authorized") is not True: raise Invalid("Confirm that the title will be acquired only from authorized sources.")
    mid=v.get("id"); kind=v.get("mediaType")
    if type(mid) is not int or mid<=0 or kind not in ("movie","tv"): raise Invalid("Invalid title.")
    data={"mediaType":kind,"mediaId":mid}
    if kind=="tv":
        seasons=v.get("seasons")
        if not isinstance(seasons,list) or not seasons or len(seasons)>100 or any(type(x) is not int or x<0 or x>100 for x in seasons): raise Invalid("Select at least one valid season.")
        data["seasons"]=sorted(set(seasons))
    result=service_api("seerr","/api/v1/request",data=data)
    return {"id":result.get("id"),"status":result.get("status")}

def arr_queue():
    def one(name):
        if not settings().get(name): return {"service":name,"items":[],"error":"Not connected."}
        try:
            v=service_api(name,"/api/v3/queue",{"page":1,"pageSize":50,"includeUnknownMovieItems":"true"} if name=="radarr" else {"page":1,"pageSize":50,"includeUnknownSeriesItems":"true"})
            return {"service":name,"items":[{"id":n.get("id"),"title":n.get("title","Untitled"),"status":n.get("status","Unknown"),"message":n.get("trackedDownloadStatus",""),"size":n.get("size",0),"left":n.get("sizeleft",0)} for n in v.get("records",[])]}
        except Exception: return {"service":name,"items":[],"error":"Queue unavailable; verify the API key and service."}
    with ThreadPoolExecutor(max_workers=2) as pool: return list(pool.map(one,("sonarr","radarr")))

def auth_header(token="", device="homeflix"):
    return {"Authorization": f'MediaBrowser Client="HomeFlix", Device="Web", DeviceId="{device}", Version="0.1.0"'+(f', Token="{token}"' if token else "")}

def jf(path, s=None, params=None, data=None, method=None):
    headers = auth_header(s["token"], s["device"]) if s else auth_header()
    return get_json(BASE + path, params, headers, data, method)

def refresh(session):
    try:
        with open_url(BASE + "/Library/Refresh", auth_header(session["token"], session["device"]), b"", "POST"): pass
    except Exception: return False
    return True

def db():
    c = sqlite3.connect(STATE / "queue.db", timeout=20)
    c.row_factory = sqlite3.Row
    return c

def init():
    STATE.mkdir(parents=True, exist_ok=True)
    for cat in ("movies","tv","videos"): (MEDIA/cat).mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, source TEXT, source_id TEXT, title TEXT, category TEXT, season INTEGER, episode INTEGER, status TEXT, message TEXT, created REAL)")
        c.execute("UPDATE jobs SET status='failed', message='Interrupted by restart; submit again.' WHERE status='downloading'")
        c.execute("CREATE TABLE IF NOT EXISTS onboarding(step TEXT PRIMARY KEY,status TEXT NOT NULL)")

def get_onboarding():
    with db() as c:
        rows=c.execute("SELECT step,status FROM onboarding").fetchall()
    progress={r["step"]:r["status"] for r in rows if r["step"] in SETUP_STEPS}
    return {"steps":progress,"finished":all(x in progress for x in SETUP_STEPS)}

def save_onboarding(data):
    step,status=data.get("step"),data.get("status")
    if step not in SETUP_STEPS or status not in ("complete","skipped","pending"):
        raise Invalid("Invalid setup step.")
    with db() as c:
        if status=="pending": c.execute("DELETE FROM onboarding WHERE step=?",(step,))
        else: c.execute("INSERT INTO onboarding(step,status) VALUES(?,?) ON CONFLICT(step) DO UPDATE SET status=excluded.status",(step,status))
    return get_onboarding()

def list_libraries(session):
    folders=jf("/Library/VirtualFolders",session)
    if not isinstance(folders,list): raise Invalid("Could not read Jellyfin libraries.")
    return [{"name":str(f.get("Name","")),"type":f.get("CollectionType"),"paths":[p for p in (f.get("Locations") or []) if isinstance(p,str)]} for f in folders if isinstance(f,dict)]

def nas_status(session):
    status={"enabled":NAS_ENABLED,"path":NAS_ROOT,"accessible":False,"directories":[],"fileCount":0}
    if not NAS_ENABLED: return status
    try:
        entries=jf("/Environment/DirectoryContents",session,{"path":NAS_ROOT,"includeFiles":"true","includeDirectories":"true"})
        if not isinstance(entries,list): raise Invalid("Invalid directory result.")
        status["accessible"]=True
        status["directories"]=sorted({e["Path"] for e in entries if e.get("Type")=="Directory" and valid_nas_path(e.get("Path")) and e.get("Path")!=NAS_ROOT})[:100]
        status["fileCount"]=sum(e.get("Type")=="File" for e in entries)
    except Exception: status["error"]="Jellyfin cannot read the NAS mount. Check the Docker overlay, share availability and permissions."
    return status

def valid_nas_path(path):
    if not isinstance(path,str): return False
    if path==NAS_ROOT: return True
    if not path.startswith(NAS_ROOT+"/"): return False
    suffix=path[len(NAS_ROOT)+1:]
    return bool(suffix and suffix not in (".","..") and "/" not in suffix and "\\" not in suffix and all(ord(c)>=32 for c in suffix))

def add_library(session, data):
    with LIBRARY_LOCK: return _add_library(session,data)

def _add_library(session, data):
    kind=data.get("type"); path=data.get("path")
    if not isinstance(kind,str) or kind not in LIBRARY_ROOTS: raise Invalid("Choose a valid library type.")
    local=path==LIBRARY_ROOTS[kind]
    if not local and (not NAS_ENABLED or not valid_nas_path(path)):
        raise Invalid("Choose a supported local library or mounted NAS folder.")
    # Verify the actual directory in Jellyfin, not the HomeFlix container.
    entries=jf("/Environment/DirectoryContents",session,{"path":path,"includeFiles":"false","includeDirectories":"true"})
    if not isinstance(entries,list): raise Invalid("Jellyfin could not read the folder.")
    libraries=list_libraries(session)
    if any(path in f["paths"] for f in libraries):
        return {"ok":True,"existing":True}
    name=LIBRARY_NAMES[kind] if local else "NAS "+LIBRARY_NAMES[kind]
    if any(f["name"].casefold()==name.casefold() for f in libraries):
        raise Invalid("A library with that name already exists. Add the folder through Jellyfin's Libraries settings.")
    query=urlencode({"name":name,"collectionType":kind,"paths":path,"refreshLibrary":"true"})
    payload=json.dumps({"LibraryOptions":{"SaveLocalMetadata":False}}).encode()
    with open_url(BASE+"/Library/VirtualFolders?"+query,{**auth_header(session["token"],session["device"]),"Content-Type":"application/json"},payload,"POST"): pass
    return {"ok":True,"existing":False}

def archive_search(q):
    safe = re.sub(r'[^\w\s-]', ' ', q)[:120]
    expression = f'mediatype:movies AND (licenseurl:*creativecommons* OR licenseurl:*publicdomain*) AND ("{safe}")'
    result = get_json("https://archive.org/advancedsearch.php?" + urlencode([("q",expression),("fl[]","identifier"),("fl[]","title"),("fl[]","year"),("fl[]","licenseurl"),("rows",24),("output","json")]))
    return [{"id":d["identifier"],"title":str(d.get("title",d["identifier"])),"year":d.get("year",""),"source":"archive","license":d.get("licenseurl",""),"url":"https://archive.org/details/"+quote(d["identifier"]),"image":"/api/archive-image/"+quote(d["identifier"])} for d in result.get("response",{}).get("docs",[]) if ARCHIVE_ID.fullmatch(d.get("identifier",""))]

def yt_search(q):
    if not YT_KEY: raise Invalid("Set YOUTUBE_API_KEY in .env to enable YouTube discovery.")
    r = get_json("https://www.googleapis.com/youtube/v3/search",{"part":"snippet","type":"video","maxResults":20,"q":q[:120],"key":YT_KEY})
    return [{"id":x["id"]["videoId"],"title":x["snippet"]["title"],"source":"youtube","year":"","url":"https://www.youtube.com/watch?v="+x["id"]["videoId"],"image":"/api/youtube-image/"+x["id"]["videoId"]} for x in r.get("items",[]) if YT_ID.fullmatch(x.get("id",{}).get("videoId",""))]

def enqueue(v):
    if v.get("authorized") is not True: raise Invalid("Confirm that you are authorized to download and store this video.")
    source, sid = v.get("source"), str(v.get("id",""))
    if source == "archive" and not ARCHIVE_ID.fullmatch(sid): raise Invalid("Invalid Archive item.")
    if source == "youtube" and (not YT_ENABLED or not YT_ID.fullmatch(sid)): raise Invalid("YouTube downloads are disabled or the video ID is invalid.")
    if source not in ("archive","youtube"): raise Invalid("Unsupported source.")
    title, category = clean(v.get("title","")), v.get("category")
    if title == "Untitled": raise Invalid("Enter a title.")
    media_folder(category,title,v.get("season"),v.get("episode"))
    job = secrets.token_hex(12)
    with db() as c:
        c.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)",(job,source,sid,title,category,v.get("season"),v.get("episode"),"queued","Waiting",time.time()))
    WAKE.set()
    return job

def update(job,status,msg):
    with db() as c: c.execute("UPDATE jobs SET status=?, message=? WHERE id=?",(status,msg[:220],job))

def download_archive(job, tmp):
    sid=job["source_id"]
    meta=get_json("https://archive.org/metadata/"+quote(sid))
    license_url = str(meta.get("metadata",{}).get("licenseurl","")).lower()
    license_host = urlsplit(license_url).hostname or ""
    if license_host not in ("creativecommons.org", "www.creativecommons.org", "publicdomainmark.org") and license_host != "publicdomain.org":
        raise Invalid("The item has no recognized open-license metadata.")
    candidates=[]
    for f in meta.get("files",[]):
        n=str(f.get("name",""))
        try: size=int(f.get("size",0))
        except (ValueError,TypeError): continue
        if Path(n).suffix.lower() in VIDEO_EXT and 0<size<=CAP and not f.get("private"):
            candidates.append((Path(n).suffix.lower() != ".mp4", -size, n, size))
    if not candidates: raise Invalid("No eligible video file within the size limit.")
    _,_,name,size=sorted(candidates)[0]
    out=tmp/("video"+Path(name).suffix.lower())
    with open_url("https://archive.org/download/"+quote(sid)+"/"+quote(name,safe=""),timeout=60) as r, out.open("wb") as f:
        count=0
        while chunk:=r.read(1024*1024):
            count+=len(chunk)
            if count>CAP: raise Invalid("Download exceeds configured size limit.")
            f.write(chunk)
        if count!=size: raise Invalid("Incomplete download.")
    return out

def download_youtube(job,tmp):
    url="https://www.youtube.com/watch?v="+job["source_id"]
    cmd=["yt-dlp","--ignore-config","--no-cache-dir","--no-playlist","--no-overwrites","--no-progress","--socket-timeout","30","--max-filesize",str(CAP),"-f","bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b","--merge-output-format","mp4","-o",str(tmp/"video.%(ext)s"),url]
    result=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3600)
    files=[p for p in tmp.iterdir() if p.suffix.lower() in VIDEO_EXT and p.stat().st_size <= CAP]
    if result.returncode or len(files)!=1: raise Invalid("YouTube download failed or exceeded the size limit. Check provider access and permissions.")
    return files[0]

def worker():
    while True:
        with db() as c:
            job=c.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
            if job: c.execute("UPDATE jobs SET status='downloading',message='Fetching video' WHERE id=?",(job["id"],))
        if not job:
            WAKE.wait(3); WAKE.clear(); continue
        try:
            if shutil.disk_usage(MEDIA).free < 256*1024**2: raise Invalid("Not enough free disk space.")
            folder,stem=media_folder(job["category"],job["title"],job["season"],job["episode"])
            # Stage on the media volume so the rename is atomic; Jellyfin scans only its category folders.
            with tempfile.TemporaryDirectory(prefix=".incoming-",dir=MEDIA) as t:
                f=download_archive(job,Path(t)) if job["source"]=="archive" else download_youtube(job,Path(t))
                folder.mkdir(parents=True,exist_ok=True)
                dest=folder/(stem+f.suffix)
                if dest.exists(): raise Invalid("A file with this title already exists.")
                f.rename(dest)
            with LOCK:
                admin = next((s.copy() for s in SESSIONS.values() if s["admin"] and s["expires"] > time.time()), None)
            scanned = bool(admin and refresh(admin))
            update(job["id"],"complete","Saved; library scan requested." if scanned else "Saved. Jellyfin will detect it or use Scan library.")
        except Exception as exc:
            update(job["id"],"failed",str(exc) if isinstance(exc,Invalid) else "Download failed; verify availability, connectivity and storage.")

class Handler(BaseHTTPRequestHandler):
    server_version="HomeFlix/0.1"
    def log_message(self, fmt, *args): pass
    def send(self,status,body,ctype="application/json",extra=None):
        if not isinstance(body,bytes): body=json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; media-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        for k,v in (extra or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def session(self):
        cookie=SimpleCookie(self.headers.get("Cookie",""))
        key=cookie["rh"].value if "rh" in cookie else ""
        with LOCK:
            s=SESSIONS.get(key)
            if s and s["expires"]>time.time(): return s,key
            SESSIONS.pop(key,None)
        return None,key
    def body(self):
        if self.headers.get("Content-Type","").split(";")[0]!="application/json": raise Invalid("Expected JSON.")
        if self.headers.get("Origin") and urlsplit(self.headers["Origin"]).netloc != self.headers.get("Host"): raise Invalid("Origin mismatch.")
        length=int(self.headers.get("Content-Length","0"))
        if not 0<length<=32768: raise Invalid("Invalid request size.")
        v=json.loads(self.rfile.read(length))
        if not isinstance(v,dict): raise Invalid("Expected an object.")
        return v
    def proxy(self,url,headers=None):
        h=dict(headers or {})
        if self.headers.get("Range"): h["Range"]=self.headers["Range"]
        with open_url(url,h,timeout=60) as r:
            ctype=r.headers.get("Content-Type","").lower()
            if "text/html" in ctype or "javascript" in ctype or "svg+xml" in ctype:
                raise Invalid("Unexpected media type.")
            self.send_response(r.status)
            self.send_header("Content-Security-Policy","default-src 'none'; sandbox")
            for k in ("Content-Type","Content-Length","Content-Range","Accept-Ranges"):
                if r.headers.get(k): self.send_header(k,r.headers[k])
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","private, max-age=300" if "/image" in self.path else "no-store")
            self.end_headers()
            try: shutil.copyfileobj(r,self.wfile,1024*128)
            except (BrokenPipeError,ConnectionResetError): pass
    def route(self,post=False):
        u=urlsplit(self.path); path=u.path; q=parse_qs(u.query); s,key=self.session()
        val=lambda k,d="":q.get(k,[d])[0]
        if path=="/health": return self.send(200,{"ok":True})
        if not post and path in ("/","/app.js","/style.css"):
            file=STATIC/({"/":"index.html","/app.js":"app.js","/style.css":"style.css"}[path])
            return self.send(200,file.read_bytes(),{"/":"text/html; charset=utf-8","/app.js":"text/javascript; charset=utf-8","/style.css":"text/css; charset=utf-8"}[path])
        if path=="/api/config" and not post: return self.send(200,{"port":PORT,"youtubeSearch":bool(YT_KEY),"youtubeDownload":YT_ENABLED,"seerrPort":int(os.getenv("SEERR_PORT","5055")),"nasEnabled":NAS_ENABLED,"hostStorage":HOST_STORAGE_ENABLED})
        if path=="/api/login" and post:
            v=self.body(); device=secrets.token_hex(16)
            response=get_json(BASE+"/Users/AuthenticateByName",headers=auth_header(device=device),data={"Username":str(v.get("username","")),"Pw":str(v.get("password",""))})
            user=response["User"]; token=secrets.token_urlsafe(32)
            with LOCK:
                for k in list(SESSIONS):
                    if SESSIONS[k]["expires"]<time.time(): del SESSIONS[k]
                SESSIONS.pop(key,None)
                SESSIONS[token]={"token":response["AccessToken"],"device":device,"user":user["Id"],"name":user["Name"],"admin":bool(user.get("Policy",{}).get("IsAdministrator")),"expires":time.time()+86400}
            return self.send(200,{"name":user["Name"]},extra={"Set-Cookie":f"rh={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400"})
        if not s: return self.send(401,{"error":"Sign in to Jellyfin first."})
        if path=="/api/logout" and post:
            self.body()
            with LOCK: SESSIONS.pop(key,None)
            return self.send(200,{"ok":True},extra={"Set-Cookie":"rh=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"})
        if path=="/api/me": return self.send(200,{"name":s["name"],"admin":s["admin"]})
        if path=="/api/items" and not post:
            params={"userId":s["user"],"recursive":"true","includeItemTypes":"Movie,Series,Video","fields":"Overview,Genres,ProductionYear,RunTimeTicks","sortBy":"DateCreated","sortOrder":"Descending","limit":min(200,max(1,int(val("limit","100"))))}
            if val("q"): params["searchTerm"]=val("q")[:120]
            if val("type") in ("Movie","Series","Video"): params["includeItemTypes"]=val("type")
            return self.send(200,jf("/Items",s,params))
        if path=="/api/resume" and not post: return self.send(200,jf("/UserItems/Resume",s,{"userId":s["user"],"limit":20,"mediaTypes":"Video"}))
        if path in ("/api/stack-options","/api/stack-configure"):
            if not s["admin"]:return self.send(403,{"error":"Administrator only."})
            if path=="/api/stack-options" and not post:
                options={}
                for name in stack_setup.ROOTS:
                    try:options[name]=stack_setup.profiles(service_api,name)
                    except Exception:options[name]=[]
                return self.send(200,options)
            if path=="/api/stack-configure" and post:
                v=self.body()
                if v.get("confirm") is not True:raise Invalid("Confirm the proposed folder and connection changes.")
                for field in ("username","password","bazarrKey"):
                    value=v.get(field,"")
                    if not isinstance(value,str) or len(value)>512 or any(ord(c)<32 for c in value):raise Invalid("Invalid credentials.")
                if not STACK_LOCK.acquire(blocking=False):raise Invalid("Setup is already running.")
                try:
                    result=stack_setup.configure(service_api,settings(),SERVICES["qbittorrent"][2],v,open_url)
                    for kind,path in LIBRARY_ROOTS.items():
                        try:
                            added=add_library(s,{"type":kind,"path":path})
                            result.append({"step":"Jellyfin "+LIBRARY_NAMES[kind],"status":"ok","message":"Folder already added." if added["existing"] else "Library added; scanning requested."})
                        except Exception:
                            result.append({"step":"Jellyfin "+LIBRARY_NAMES[kind],"status":"review","message":"Could not create automatically. Review Jellyfin libraries."})
                    return self.send(200,result)
                finally:STACK_LOCK.release()
        if path in ("/api/onboarding","/api/libraries","/api/nas","/api/add-library"):
            if not s["admin"]: return self.send(403,{"error":"Administrator only."})
            if path=="/api/onboarding": return self.send(200,save_onboarding(self.body()) if post else get_onboarding())
            if path=="/api/libraries" and not post: return self.send(200,list_libraries(s))
            if path=="/api/nas" and not post: return self.send(200,nas_status(s))
            if path=="/api/add-library" and post: return self.send(200,add_library(s,self.body()))
        if path in ("/api/services","/api/integration","/api/arr-queue","/api/request","/api/seasons"):
            if not s["admin"]: return self.send(403,{"error":"Administrator only."})
            if path=="/api/services" and not post:
                with ThreadPoolExecutor(max_workers=7) as pool:
                    return self.send(200,list(pool.map(service_status,SERVICES)))
            if path=="/api/integration" and post:
                v=self.body()
                name=v.get("service"); token=v.get("key")
                if name not in KEY_SERVICES or not isinstance(token,str): raise Invalid("Invalid integration.")
                if token:
                    if len(token)>256 or any(ord(c)<33 or ord(c)>126 for c in token): raise Invalid("Invalid API key.")
                    try: service_api(name,SERVICES[name][3],key=token)
                    except Exception: raise Invalid("Could not verify key against "+SERVICES[name][0]+".")
                set_key(name,token)
                return self.send(200,{"ok":True})
            if path=="/api/arr-queue" and not post: return self.send(200,arr_queue())
            if path=="/api/request" and post: return self.send(201,seerr_request(self.body()))
            if path=="/api/seasons" and not post:
                mid=int(val("id"))
                if mid<=0: raise Invalid("Invalid TV title.")
                result=service_api("seerr","/api/v1/tv/"+str(mid))
                return self.send(200,[{"number":x["seasonNumber"],"name":x.get("name","Season "+str(x["seasonNumber"])),"episodes":x.get("episodeCount",0)} for x in result.get("seasons",[]) if type(x.get("seasonNumber")) is int])
        if path=="/api/discover" and not post:
            if not val("q").strip(): raise Invalid("Enter something to search.")
            if val("source")=="seerr":
                if not s["admin"]: return self.send(403,{"error":"Use Seerr directly to request titles with your own account."})
                return self.send(200,seerr_search(val("q")))
            return self.send(200,yt_search(val("q")) if val("source")=="youtube" else archive_search(val("q")))
        if path=="/api/jobs":
            if not s["admin"]: return self.send(403,{"error":"Only administrators can manage download jobs."})
            if post: return self.send(201,{"id":enqueue(self.body())})
            with db() as c: return self.send(200,[dict(x) for x in c.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT 100")])
        if path=="/api/refresh" and post:
            self.body()
            if not s["admin"]: return self.send(403,{"error":"Administrator only."})
            return self.send(200 if (ok:=refresh(s)) else 502,{"ok":ok,"error":None if ok else "Library refresh failed."})
        match=re.fullmatch(r"/api/(item|episodes|image|video|progress)/([\w-]+)",path)
        if match and JID.fullmatch(match[2]):
            kind,i=match.groups()
            if kind=="item" and not post: return self.send(200,jf("/Items/"+i,s,{"userId":s["user"]}))
            if kind=="episodes" and not post: return self.send(200,jf("/Shows/"+i+"/Episodes",s,{"userId":s["user"],"fields":"Overview","limit":300}))
            if kind=="image" and not post: return self.proxy(BASE+"/Items/"+i+"/Images/"+("Backdrop/0" if val("type")=="backdrop" else "Primary")+"?maxWidth="+("1600" if val("type")=="backdrop" else "450")+"&quality=85",auth_header(s["token"],s["device"]))
            if kind=="video" and not post: return self.proxy(BASE+"/Videos/"+i+"/stream?static=true",auth_header(s["token"],s["device"]))
            if kind=="progress" and post:
                v=self.body(); seconds=max(0,float(v.get("seconds",0))); action=v.get("action","Progress")
                if action not in ("Playing","Progress","Stopped"): raise Invalid("Invalid action.")
                dest="/Sessions/Playing"+("" if action=="Playing" else "/"+action)
                payload=json.dumps({"ItemId":i,"PositionTicks":int(seconds*10000000),"IsPaused":bool(v.get("paused",False)),"PlayMethod":"DirectPlay"}).encode()
                with open_url(BASE+dest,{**auth_header(s["token"],s["device"]),"Content-Type":"application/json"},payload,"POST"): pass
                return self.send(200,{"ok":True})
        if not post and path.startswith("/api/tmdb-image/"):
            name=path.rsplit("/",1)[-1]
            if re.fullmatch(r"[A-Za-z0-9_-]+\.(?:jpg|png|webp)",name): return self.proxy("https://image.tmdb.org/t/p/w342/"+name)
        if not post and path.startswith("/api/archive-image/"):
            ident=path.rsplit("/",1)[-1]
            if ARCHIVE_ID.fullmatch(ident): return self.proxy("https://archive.org/services/img/"+quote(ident))
        if not post and path.startswith("/api/youtube-image/"):
            ident=path.rsplit("/",1)[-1]
            if YT_ID.fullmatch(ident): return self.proxy("https://i.ytimg.com/vi/"+ident+"/hqdefault.jpg")
        return self.send(404,{"error":"Not found."})
    def handle_route(self,post=False):
        try: self.route(post)
        except (BrokenPipeError,ConnectionResetError): pass
        except Invalid as e: self.send(400,{"error":str(e)})
        except (ValueError,TypeError): self.send(400,{"error":"Invalid request."})
        except HTTPError as e:
            self.send(e.code if e.code in (401,403,404,416) else 502,{"error":"Upstream service rejected the request."})
        except (URLError,TimeoutError): self.send(503,{"error":"Service unavailable. Check Jellyfin setup and network."})
        except Exception: self.send(500,{"error":"Unexpected server error."})
    def do_GET(self): self.handle_route()
    def do_POST(self): self.handle_route(True)

if __name__=="__main__":
    init()
    threading.Thread(target=worker,daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0",8080),Handler).serve_forever()
