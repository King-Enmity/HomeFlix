# HomeFlix

**Your media. Your server. Your rules.**

HomeFlix is an original, Docker-hosted streaming frontend and media management platform. This is **v0.4 development**, intended for local evaluation on a workstation. Jellyfin provides the media engine, while existing applications provide specialized discovery, automation, subtitles and downloads.

## Start

Install Docker Engine/Desktop with Docker Compose v2. Allocate adequate disk space and memory for eight long-running services.

```sh
git clone --branch Development https://github.com/King-Enmity/HomeFlix.git
cd HomeFlix
docker compose up -d --build
```

If you cloned previously:

```sh
git switch Development
git pull --ff-only origin Development
docker compose up -d --build
```

Open **http://localhost:8080**. The containers may take several minutes to start for the first time. Use `docker compose ps` to inspect status and `docker compose logs -f homeflix` to troubleshoot.

### First-run setup

Docker starts the services and creates storage directories automatically. Users still need to configure the upstream services one time. The HomeFlix **Setup** wizard opens automatically for administrators after sign-in until all steps have been completed or skipped. It remembers progress in the server database and includes service links, exact connection values, API-key tests, default library creation, and NAS setup.

1. **Jellyfin**: Open http://localhost:8096, create your administrator account, and add Movies (`/data/media/movies`), Shows (`/data/media/tv`), and Home Videos (`/data/media/videos`). Finish the startup wizard. You may skip adding libraries in the Jellyfin wizard and create them in HomeFlix with one click instead. Sign in to HomeFlix using this Jellyfin account.
2. **qBittorrent**: Open http://localhost:8081. The default user is `admin`; find its initial temporary password with `docker compose logs qbittorrent`. Change the password. Set the default save path to `/data/downloads` and optional incomplete path to `/data/downloads/incomplete`. Use only sources you have permission to acquire.
3. **Sonarr and Radarr**: Open their interfaces, configure authentication, set a quality profile and add root folders `/data/media/tv` and `/data/media/movies` respectively. Configure qBittorrent as a download client, using hostname `qbittorrent`, port `8081` (or the value of QBITTORRENT_PORT), the credentials from step 2, and separate categories (e.g. `tv` and `movies`). Enable completed-download handling. Keep the same /data paths for all services.
4. **Prowlarr**: Configure permitted indexers, connect Sonarr at `http://sonarr:8989` and Radarr at `http://radarr:7878` using each application's API key. Enter `http://prowlarr:9696` as the Prowlarr server URL when needed. Do not configure sources that distribute content without authorization.
5. **Seerr**: Complete the first-run wizard at http://localhost:5055, using Jellyfin admin authentication and `http://jellyfin:8096`. Enable the libraries from step 1. Add the Sonarr and Radarr servers via their internal addresses, with their API keys and desired default roots/profiles.
6. **Bazarr (optional)**: Configure authentication, connect Sonarr and Radarr using those same internal URLs, select permitted subtitle providers, preferences and language profiles.
7. **HomeFlix**: Go to Setup. Use the automatic key import command below or enter API keys manually. Keys are validated against each service and stored in the private HomeFlix state volume, never in Git or returned to the browser.

For all container-to-container settings, use the Docker service name, **not localhost**. Host ports may be customized, but internal ports remain fixed except qBittorrent (its internal web port matches QBITTORRENT_PORT). If you use HomeFlix from another device, administration links may be unreachable by design; configure from the Docker host.

## Automatically connect API keys

Once Sonarr, Radarr, Prowlarr and Seerr have started and their initial account setup is done, run this from the HomeFlix repository in PowerShell or a Linux terminal:

```sh
docker compose --profile tools run --rm --build --no-deps key-import
```

An isolated one-shot container reads the already-generated keys from Sonarr/Radarr/Prowlarr's `config.xml` and Seerr's `settings.json`. The configuration volumes are read-only, no Docker socket or elevated privileges are needed, and no keys are printed or generated. Each key is tested against its service API before being saved to the private HomeFlix state volume. It does not restart your services or edit their configurations. Existing keys are preserved when a service cannot be verified. Invalid or incomplete imports return a nonzero exit status; you can finish setup and rerun it safely.

If you're using a NAS overlay, you can use the same command with the corresponding `-f compose.yaml -f compose.nas*.yaml` options before `--profile tools`. Use the actual overlay filename, not the literal wildcard.

Open HomeFlix → Setup and click **Refresh connection checks**. The wizard displays which integrations are connected. If the helper cannot read a service's config (e.g. a custom UID/GID), a settings file has not appeared yet, or an upstream app has changed its configuration format, use manual entry instead. There is no reason to create new keys or rotate existing ones just for HomeFlix.

| Service | Manual key location | Where it's used |
| --- | --- | --- |
| Sonarr | http://localhost:8989 → Settings → General → Security → API Key | HomeFlix, Prowlarr, Seerr and Bazarr |
| Radarr | http://localhost:7878 → Settings → General → Security → API Key | HomeFlix, Prowlarr, Seerr and Bazarr |
| Prowlarr | http://localhost:9696 → Settings → General → Security → API Key | HomeFlix |
| Seerr | http://localhost:5055 → Settings → General → API Key | HomeFlix |
| Jellyfin | No key needed | Sign in using Jellyfin username/password |
| qBittorrent | No key needed | Local username/password for Sonarr and Radarr |
| Bazarr | No Bazarr key needed for HomeFlix | Uses Sonarr and Radarr keys |

For the *arr apps, enable Show Advanced in Settings if the API Key field is hidden. Copy the existing key, not the account password, and paste it into the matching HomeFlix Setup connection form; click **Test & connect**. The UI also links directly to the respective settings pages.

The import **only connects HomeFlix to these services**. Prowlarr, Seerr and Bazarr still need their own Sonarr/Radarr connections set in their native UIs; use the same keys from the table above. Sonarr/Radarr still require the qBittorrent account, root folders, profiles and authorized media sources. The optional YouTube Data API is an external Google Cloud key and cannot be generated by this local importer. Treat all API keys as passwords.

## Connect the stack automatically

After importing API keys, go to **HomeFlix → Setup → Connect your media stack**. Enter the permanent qBittorrent username/password and select the desired quality profiles for movies and shows. Paste a Bazarr API key if you want automatic subtitle-service connections (Bazarr → Settings → General → Security).

Click **Connect missing services** and review each result. The tool creates missing resources using the live application schemas and fixed internal Docker service names:

- qBittorrent default download directory, incomplete folder and movies/TV categories.
- Sonarr/Radarr root folders and qBittorrent clients.
- Prowlarr application connections to Sonarr and Radarr (no indexers added).
- Seerr default Sonarr/Radarr connections, once Seerr has completed its initial Jellyfin setup and its API key has been imported.
- Bazarr Sonarr/Radarr connection settings, if its API key was supplied.
- Default Jellyfin libraries.

You can run this before Seerr setup to prepare roots and clients, then rerun after Seerr is signed in and its key imported. It preserves existing matching resources and reports conflicts for manual review. It will not change qBittorrent save paths when existing torrents are present unless the paths already match. It does not configure accounts, add sources, disable authentication, change existing quality settings, move existing files, or download anything. Passwords are forwarded to the relevant services and are not stored by HomeFlix. The native services store their own connection credentials. Do not paste credentials into chat or logs.

### Seerr initial screen and Windows volume warning

At http://localhost:5055 choose Jellyfin. In the **Jellyfin URL** field (where http:// is already displayed), enter **jellyfin**. Port **8096**, SSL unchecked, URL Base blank. Sign in with the Jellyfin administrator account and your email. Do not use localhost inside Docker.

The Seerr setup screen may warn that /app/config is not correctly mounted on Docker Desktop for Windows even when using a named volume. The [official Seerr Docker guide](https://docs.seerr.dev/getting-started/docker/) documents this warning for named volumes. Verify rather than delete or replace your configuration volume:

```powershell
docker inspect --format '{{range .Mounts}}{{println .Type .Name .Destination}}{{end}}' (docker compose ps -q seerr)
```

Expect a named volume ending in seerr_config mounted at /app/config. If present, keep it. If the volume is absent, stop and investigate rather than running down -v. If Seerr cannot connect, test its internal network:

```powershell
docker compose exec -T seerr node -e "fetch('http://jellyfin:8096/System/Info/Public').then(r=>console.log('HTTP status:',r.status)).catch(e=>console.error(e.cause||e))"
```

Expect HTTP 200. Once Seerr setup finishes, rerun key-import and Connect missing services.

## Services

| Service | Local UI | Purpose |
| --- | --- | --- |
| HomeFlix | http://localhost:8080 | Original unified streaming UI |
| Jellyfin | http://localhost:8096 | Library, accounts and playback |
| Seerr | http://localhost:5055 | Movie and series discovery and requests |
| Sonarr | http://localhost:8989 | Series management |
| Radarr | http://localhost:7878 | Movie management |
| Prowlarr | http://localhost:9696 | Authorized indexer management |
| Bazarr | http://localhost:6767 | Subtitles |
| qBittorrent | http://localhost:8081 | Download client |

### Using HomeFlix

- **Home:** a featured title, Continue Watching, recent library additions, films, series and videos.
- **Films / Series / Videos:** browse and search Jellyfin, select episodes, and play directly in the browser. Unsupported codecs, transcoding, subtitle and alternate audio selection are handled by the Jellyfin fallback.
- **Discover:** administrators can search the Seerr catalog and submit movie or selected-season requests using the configured administrative API key. Seerr sends approved requests to Sonarr/Radarr; those services perform acquisition/import according to your existing authorized provider and client settings. Non-administrators use the direct Seerr link to request titles under their own permissions. HomeFlix also supports open-license Internet Archive search and optional authorized YouTube video import.
- **Downloads:** administrators see separate Sonarr and Radarr active queues and the persistent HomeFlix video import queue. Use Scan Library to request a Jellyfin scan; automatic detection depends on Jellyfin configuration.
- **Setup:** an eight-step persistent first-run wizard, service reachability, API-key verification, one-click local library creation, read-only NAS library creation, and links to upstream applications. Upstream account creation and detailed configuration still happen in their native interfaces.

## Existing movies on a NAS (Windows or Linux)

Jellyfin reads media files directly from a mounted filesystem. HomeFlix supports **three optional NAS overlays** and always mounts the existing library **read-only** at `/nas/media` in Jellyfin. The original storage and new downloads stay separate, and the Jellyfin database/cache remain on local Docker volumes.

Choose exactly **one** method. If you already have a working deployment, pull the new code on the Development branch; the Compose project name and existing volumes are unchanged.

### Windows Docker Desktop: SMB share

Use Linux containers. On the NAS, create a dedicated user with read-only access to your media share. In PowerShell, in the HomeFlix repository, create a private .env if one does not exist:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set the following (examples only; replace with your NAS details):

```dotenv
NAS_HOST=192.168.1.10
NAS_SHARE=Media
NAS_SMB_USER=homeflix_reader
NAS_SMB_PASSWORD='your-private-password'
NAS_SMB_VERSION=3.0
```

NAS_SHARE is the SMB share name, not a Windows drive letter or full UNC path. For example, if File Explorer opens `\\192.168.1.10\Media`, use the host and share values shown above. If the share contains both Movies and TV, select the separate folders later in HomeFlix.

Start the stack using the SMB overlay:

```sh
docker compose -f compose.yaml -f compose.nas-smb.yaml up -d --build
```

Docker's local CIFS volume driver requires kernel support and NAS connectivity from the Docker daemon/VM. This method is intended for Linux containers on Windows Docker Desktop and Linux Engine; actual support depends on the backend and network. A mapped Windows drive alone may not be accessible from the Docker daemon. If direct SMB fails, try the existing-folder option below using a Docker-accessible mount, or run Docker on Linux.

**Security:** the direct SMB driver's volume options include your NAS username/password and can be inspected by Docker administrators. Never share your .env, volume inspect output, or expanded Compose configuration. Use a read-only, restricted account, or mount the share on the host with protected credentials and use the bind option. Passwords containing commas are not supported by this comma-separated driver configuration; use a host mount in that case. Do not commit any credentials.

### Windows or Linux: already-mounted NAS folder

Mount the NAS at a local directory accessible to the Docker daemon. On Linux this can be an authenticated CIFS or NFS mount at `/mnt/nas/media`. On Windows, use a folder that Docker Desktop can actually access (a local folder such as `C:/Media` is supported for existing files; a network/mapped folder is backend-dependent). Verify the source exists and contains your media before starting. No directory will be created if the source path is missing.

Set in .env, choosing the correct path:

```dotenv
# Windows example:
NAS_MEDIA_PATH=C:/Media
# Linux example (use instead on Linux):
# NAS_MEDIA_PATH=/mnt/nas/media
```

```sh
docker compose -f compose.yaml -f compose.nas.yaml up -d --build
```

Mount the share before starting Docker and keep it online. To move from Windows to Linux, mount the NAS on the Linux host, change the host path, and reuse the same container path (/nas/media). Migrate Jellyfin configuration and other Docker volumes separately if you want to retain their accounts/library metadata.

### Linux / supported Docker: NFSv4

Enable NFS on the NAS, grant the Docker daemon's actual network address access to the export, and use a read-only export if possible. Set:

```dotenv
NAS_HOST=192.168.1.10
NAS_EXPORT=/volume1/Media
```

```sh
docker compose -f compose.yaml -f compose.nas-nfs.yaml up -d --build
```

The actual NFS export path depends on your NAS. Docker must support NFSv4 and be able to reach it. Do not mount more than one overlay concurrently.

### Verify and add movies

After the stack starts, open http://localhost:8080, sign in as a Jellyfin administrator, select **Setup → NAS library** and refresh checks. When Jellyfin reports the NAS as accessible, choose the folder containing your movies (for example `/nas/media/Movies`) and the Movies library type. Click **Add NAS library**. Jellyfin will scan the share and the movies will appear in the HomeFlix film library when scanning completes. For a more deeply nested path, use Jellyfin Dashboard → Libraries → Add Media Library manually.

To troubleshoot the SMB variant, verify the container can list the path:

```sh
docker compose -f compose.yaml -f compose.nas-smb.yaml exec jellyfin ls -la /nas/media
```

For bind/NFS variants, substitute the respective overlay filename. If the NAS is disconnected, do not scan or start maintenance tasks until it is reachable. Avoid creating a library over an empty or stale host mount; an unreachable NAS can cause Jellyfin library entries to disappear. Keep using the same overlay for future starts, updates and diagnostics. Existing Docker named volume options are retained; after changing direct NAS credentials/export, stop the stack and recreate **only** the dedicated external NAS volume (not the media or config volumes), or use a host bind mount. Never run `down -v`.

The NAS overlay is deliberately a playback-only existing library. Sonarr, Radarr, HomeFlix imports and qBittorrent still use the writable /data media volume. Storing **new downloads** on the NAS requires a separately configured writable location and permissions; do not use the read-only library as an automation root.

## Storage

The storage-init container prepares a shared persistent Docker volume. All importer and media management services see:
```
/data
  /media
    /movies
    /tv
    /videos
  /downloads
    /movies
    /tv
    /incomplete
```
Jellyfin reads /data (read-only); Sonarr, Radarr, Bazarr, qBittorrent and HomeFlix use the same volume. This avoids path mapping mismatches and supports hardlinks where the storage/client permits. Config and app state use separate persistent volumes. Import your own media using `docker compose cp` or a custom Compose override for your NAS/host path. Example:
```sh
docker compose exec homeflix mkdir -p "/data/media/movies/My Movie (2024)"
docker compose cp "./My Movie.mp4" "homeflix:/data/media/movies/My Movie (2024)/My Movie (2024).mp4"
```
Scan the library afterward.

## Choose managed download and final library folders

By default both live in the persistent Docker data volume. If you want ordinary host paths, use the optional `compose.storage.yaml` overlay. This maps two independent host directories to the exact same internal paths for every media service. Example in Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force D:/HomeFlixMedia/downloads,D:/HomeFlixMedia/library
```

Add to your private .env:

```dotenv
HOMEFLIX_DOWNLOAD_PATH=D:/HomeFlixMedia/downloads
HOMEFLIX_LIBRARY_PATH=D:/HomeFlixMedia/library
```

On Linux, choose for example /srv/homeflix/downloads and /srv/homeflix/library, with read/write permissions for PUID/PGID. Create the directories before starting; the overlay does not create missing host mount roots. It creates the managed subdirectories and only attempts to set ownership on newly created subfolders. Ensure all directories are writable by the media user. Do not put application databases on SMB/NFS.

```powershell
docker compose -f compose.yaml -f compose.storage.yaml up -d --build
```

| Purpose | Container path | With Windows example |
| --- | --- | --- |
| Incomplete downloads | /data/downloads/incomplete | D:/HomeFlixMedia/downloads/incomplete |
| Movie downloads | /data/downloads/movies | D:/HomeFlixMedia/downloads/movies |
| TV downloads | /data/downloads/tv | D:/HomeFlixMedia/downloads/tv |
| Finished movies | /data/media/movies | D:/HomeFlixMedia/library/movies |
| Finished TV | /data/media/tv | D:/HomeFlixMedia/library/tv |
| Other videos | /data/media/videos | D:/HomeFlixMedia/library/videos |

An accessible, separately writable NAS directory can be used as HOMEFLIX_LIBRARY_PATH if Docker supports it. Keep existing NAS media separate using the read-only NAS overlay. Include both overlays when desired, and keep using the same files during subsequent updates:

```powershell
docker compose -f compose.yaml -f compose.storage.yaml -f compose.nas-smb.yaml up -d --build
```

Switching mounts does not migrate files from the old Docker data volume. Back up and migrate first; the old volume remains intact but its media and download subpaths are hidden by the bind mounts. Separate mounts may prevent hardlinks or atomic moves; imports may copy files, so allow sufficient disk space. Do not run down -v. For best hardlink support, the default single data volume is preferable.

## Optional configuration

Copy `.env.example` to `.env` and edit as needed. Do not commit the file. PUID/PGID default to 1000; on Linux set them to your intended media owner before first start. A custom UID/GID must have compatible existing volume permissions. Configure named-volume backup separately; do not switch storage without migrating your files.

`BIND_ADDRESS` defaults to 127.0.0.1 for HomeFlix, Jellyfin and Seerr. `ADMIN_BIND_ADDRESS` defaults to 127.0.0.1 for the administration interfaces. For trusted LAN clients, change BIND_ADDRESS to 0.0.0.0 only after configuring accounts and firewall restrictions; leave administrative interfaces local. Do not expose these development HTTP endpoints to the WAN.

YouTube discovery requires a YouTube Data API v3 key in YOUTUBE_API_KEY. YouTube downloads are off by default, and require explicit ENABLE_YOUTUBE_DOWNLOADS=true with permission from both the rights holder and provider. The downloader does not accept credentials, cookies or circumvention options. Use official viewing/export methods where downloads are not permitted. The known-ID import option works without an API key. Internet Archive downloads require recognized open-license metadata and manual rights confirmation; license metadata is not proof of permission.

MAX_DOWNLOAD_BYTES defaults to 5 GiB per file. The archive downloader enforces the limit while transferring; YouTube temporary streams may use additional disk space.

## Repeatable development reset

Use these scripts for a **clean initial setup test**. They stop the HomeFlix project, remove only its known application configuration volumes, and rebuild the stack. All accounts, API connections, setup progress, watch history and service settings in those volumes are erased. **The default reset preserves the HomeFlix data volume, NAS data and host media folders.** It also preserves .env, Git and any custom host paths.

Windows PowerShell (from the repository):
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\reset-dev.ps1
```

Linux:
```sh
bash reset-dev.sh
```

Type RESET at the confirmation prompt. Use the same options as the prior deployment: `-Storage` or `--storage` for custom download/library paths; `-Nas smb` or `--nas smb` (alternatives bind, nfs) for the existing NAS overlay. If using both, pass both. Use `-NoStart` or `--no-start` to stop after removing configuration volumes.

**Only if you want a completely empty Docker-managed media library and download storage**, add `-WipeMedia` (PowerShell) or `--wipe-media` (Linux). This requires typing RESET AND DELETE MEDIA and permanently deletes the HomeFlix Docker data volume. It never wipes NAS or ordinary host folders; if media is stored there it will still exist. Back up anything worth keeping. The scripts validate the Compose config first and remove only explicitly allowlisted HomeFlix-labeled volumes; they never use system prune, down -v or force volume removal.

Bazarr Jellyfin integration: use `http://jellyfin:8096` rather than localhost. Create a dedicated Bazarr API key in Jellyfin Dashboard → API Keys, then paste it into Bazarr Settings → Integrations → Jellyfin. This optional integration refreshes Jellyfin after subtitles change. Use the new key after each configuration reset.

## Maintenance

```sh
docker compose ps
docker compose logs -f homeflix sonarr radarr seerr
docker compose stop
docker compose up -d
docker compose down
```

**Do not use docker compose down -v** unless you intend to delete the stored media and all app configuration. Back up named volumes regularly. Image tags are configurable; v0.1 uses upstream latest tags for development and should be pinned to tested versions before a release.

## Current limitations

This is a development baseline, not a production release. HomeFlix's original interface uses Jellyfin as the video backend; Plex support is a future adapter. The wizard guides account setup and can create missing service connections, folders and libraries. Creating upstream accounts, Seerr’s initial Jellyfin login, provider setup, and conflicting existing settings still require manual review. API integrations provide limited administrative search, request, queue and health features; full account-aware Seerr permissions, automation of all setup, request approvals within HomeFlix, provider configuration, retry/cancel jobs, adaptive streaming, smart TV/mobile apps, and production hardening are not implemented yet.

The local Python HTTP server is intended for trusted local evaluation. Sessions expire and are lost when HomeFlix restarts. Before remote access, add TLS, secure cookies, login throttling, a production-grade HTTP server, audit logs and further authorization/security review.

### Consumer experience

HomeFlix uses a distinct cinema-inspired interface with a featured title from your Jellyfin library, real artwork, title metadata, scrolling shelves, Continue Watching and a dedicated player. Use the left/right arrow keys within a shelf to navigate titles and Enter to select one. The Manage menu keeps Downloads and Setup separate from the household viewing interface and is shown only to administrators.

Playback is direct in the browser, with native playback controls, ten-second seek buttons, full screen when supported, and progress reporting to Jellyfin. Unsupported codecs, transcoding, audio/subtitle selection and native TV apps still rely on Jellyfin. HomeFlix does not yet provide custom recommendations, profile management, or a native smart-TV client.

### Test locally

```sh
python -m unittest discover -s tests -v
node --check static/app.js
docker compose config --quiet
docker compose up -d --build
```

Mock HTTP integration tests and key import tests verify safe config parsing, key validation, partial imports and secret-free output, idempotent stack schema configuration and existing-download preservation, Jellyfin login, administrator access, library browsing, video queue submission, integration key management, Seerr request validation, combined queues, setup progress persistence, NAS path validation and mocked Jellyfin library creation, static assets and health. No live Docker daemon was available at implementation time; verify image builds, first-run services, actual playback, requests, imports, permissions and live API compatibility on your workstation.

## Branch policy

Exactly four long-lived branches: `main`, `Stable`, `Coming-soon`, `Development`. All active coding and testing happens on Development. Promote validated changes to Coming-soon, then Stable, then main only with maintainer approval. Never create additional branches or commit credentials.

## Upstream resources

- [Jellyfin](https://jellyfin.org/docs/general/installation/container/)
- [Seerr](https://docs.seerr.dev/getting-started/docker/)
- [Seerr API](https://docs.seerr.dev/api/)
- [LinuxServer Sonarr](https://docs.linuxserver.io/images/docker-sonarr/)
- [LinuxServer Radarr](https://docs.linuxserver.io/images/docker-radarr/)
- [LinuxServer Prowlarr](https://docs.linuxserver.io/images/docker-prowlarr/)
- [LinuxServer Bazarr](https://docs.linuxserver.io/images/docker-bazarr/)
- [LinuxServer qBittorrent](https://docs.linuxserver.io/images/docker-qbittorrent/)

HomeFlix is independent of these applications and does not redistribute their source code.
