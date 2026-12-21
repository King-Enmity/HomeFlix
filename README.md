# HomeFlix

**Your media. Your server. Your rules.**

HomeFlix is a planned self-hosted media platform that brings media discovery, authorized acquisition, library management and playback together behind one original, consumer-friendly interface.

## Project status

Planning and architecture. No deployable release has been published yet.

The intended installation experience is one Docker Compose command after basic configuration, with persistent storage and a unified setup wizard.

## Proposed architecture

- HomeFlix: unified user-facing web application and administration dashboard.
- Media engine: Jellyfin is the initial candidate; Plex support is under consideration.
- Media automation: potential integrations with Sonarr, Radarr, Prowlarr, Seerr and Bazarr.
- Download clients: configurable clients for media users have rights to acquire.
- Videos: optional authorized video source integrations.
- Shared storage: consistent paths for downloaded and organized media.

The precise service selection, interface design and implementation will be decided before development.

## Branch policy

This repository uses exactly four permanent branches:

| Branch | Role |
| --- | --- |
| `main` | Default project branch and approved release history. |
| `Stable` | Tested, recommended release builds. |
| `Coming-soon` | Preview and release-candidate builds awaiting validation. |
| `Development` | Active development, integration, and workstation testing. |

Development changes start on `Development`. Promote validated commits to `Coming-soon`, then to `Stable`, then to `main` with maintainer approval. Use the existing four branches for any pull requests. Do not create feature, hotfix, temporary, or automated dependency branches. Do not delete permanent branches.

The repository uses GitHub's default spelling `main` (lowercase); the other three names are case-sensitive as listed.

## Development

When implementation begins, clone the repository and check out the development branch:

```sh
git clone --branch Development https://github.com/King-Enmity/HomeFlix.git
cd HomeFlix
```

Docker build instructions will be added when a tested runnable application is available.

HomeFlix is not affiliated with any of the upstream applications it may integrate.
