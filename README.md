# HomeFlix

**Your media. Your server. Your rules.**

HomeFlix is an original, Docker-hosted streaming frontend and media management platform. This is **v0.1 development**, intended for local evaluation on a workstation. Jellyfin provides the media engine, while existing applications provide specialized discovery, automation, subtitles and downloads.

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

Docker starts the services and creates storage directories automatically. Users still need to configure the upstream services one time. The HomeFlix **Setup** page provides step-by-step instructions and service links after signing in.

1. **Jellyfin**: Open http://localhost:8096, create your administrator account, and add Movies (`/data/media/movies`), Shows (`/data/media/tv`), and Home Videos (`/data/media/videos`). Finish the startup wizard. Sign in to HomeFlix using this Jellyfin account.
2. **qBittorrent**: Open http://localhost:8081. The default user is `admin`; find its initial temporary password with `docker compose logs qbittorrent`. Change the password. Set the default save path to `/data/downloads` and optional incomplete path to `/data/downloads/incomplete`. Use only sources you have permission to acquire.
3. **Sonarr and Radarr**: Open their interfaces, configure authentication, set a quality profile and add root folders `/data/media/tv` and `/data/media/movies` respectively. Configure qBittorrent as a download client, using hostname `qbittorrent`, port `8081` (or the value of QBITTORRENT_PORT), the credentials from step 2, and separate categories (e.g. `tv` and `movies`). Enable completed-download handling. Keep the same /data paths for all services.
4. **Prowlarr**: Configure permitted indexers, connect Sonarr at `http://sonarr:8989` and Radarr at `http://radarr:7878` using each application's API key. Enter `http://prowlarr:9696` as the Prowlarr server URL when needed. Do not configure sources that distribute content without authorization.
5. **Seerr**: Complete the first-run wizard at http://localhost:5055, using Jellyfin admin authentication and `http://jellyfin:8096`. Enable the libraries from step 1. Add the Sonarr and Radarr servers via their internal addresses, with their API keys and desired default roots/profiles.
6. **Bazarr (optional)**: Configure authentication, connect Sonarr and Radarr using those same internal URLs, select permitted subtitle providers, preferences and language profiles.
7. **HomeFlix**: Go to Setup. Enter the API keys for Seerr, Radarr, Sonarr and optionally Prowlarr (from each application's settings). Keys are validated against each service and stored in the private HomeFlix state volume, never in Git or returned to the browser.

For all container-to-container settings, use the Docker service name, **not localhost**. Host ports may be customized, but internal ports remain fixed except qBittorrent (its internal web port matches QBITTORRENT_PORT). If you use HomeFlix from another device, administration links may be unreachable by design; configure from the Docker host.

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
- **Setup:** guided configuration, service reachability, API verification and links to upstream applications. It is not yet a fully automated configuration wizard.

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

## Optional configuration

Copy `.env.example` to `.env` and edit as needed. Do not commit the file. PUID/PGID default to 1000; on Linux set them to your intended media owner before first start. A custom UID/GID must have compatible existing volume permissions. Configure named-volume backup separately; do not switch storage without migrating your files.

`BIND_ADDRESS` defaults to 127.0.0.1 for HomeFlix, Jellyfin and Seerr. `ADMIN_BIND_ADDRESS` defaults to 127.0.0.1 for the administration interfaces. For trusted LAN clients, change BIND_ADDRESS to 0.0.0.0 only after configuring accounts and firewall restrictions; leave administrative interfaces local. Do not expose these development HTTP endpoints to the WAN.

YouTube discovery requires a YouTube Data API v3 key in YOUTUBE_API_KEY. YouTube downloads are off by default, and require explicit ENABLE_YOUTUBE_DOWNLOADS=true with permission from both the rights holder and provider. The downloader does not accept credentials, cookies or circumvention options. Use official viewing/export methods where downloads are not permitted. The known-ID import option works without an API key. Internet Archive downloads require recognized open-license metadata and manual rights confirmation; license metadata is not proof of permission.

MAX_DOWNLOAD_BYTES defaults to 5 GiB per file. The archive downloader enforces the limit while transferring; YouTube temporary streams may use additional disk space.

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

This is a development baseline, not a production release. HomeFlix's original interface uses Jellyfin as the video backend; Plex support is a future adapter. The initial setup requires connecting each upstream service in its UI. API integrations provide limited administrative search, request, queue and health features; full account-aware Seerr permissions, automation of all setup, request approvals within HomeFlix, provider configuration, retry/cancel jobs, adaptive streaming, smart TV/mobile apps, and production hardening are not implemented yet.

The local Python HTTP server is intended for trusted local evaluation. Sessions expire and are lost when HomeFlix restarts. Before remote access, add TLS, secure cookies, login throttling, a production-grade HTTP server, audit logs and further authorization/security review.

### Test locally

```sh
python -m unittest discover -s tests -v
node --check static/app.js
docker compose config --quiet
docker compose up -d --build
```

Mock HTTP integration tests verify Jellyfin login, administrator access, library browsing, video queue submission, integration key management, Seerr request validation, combined queues, static assets and health. No live Docker daemon was available at implementation time; verify image builds, first-run services, actual playback, requests, imports, permissions and live API compatibility on your workstation.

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
