#!/usr/bin/env bash
# Reset only HomeFlix-managed configuration volumes by default.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
project=homeflix
wipe_media=false
storage=false
nas=none
no_start=false
while (($#)); do
 case "$1" in
   --wipe-media) wipe_media=true;;
   --storage) storage=true;;
   --nas) shift; nas="${1:-}"; case "$nas" in none|bind|smb|nfs) ;; *) echo 'Choose --nas none|bind|smb|nfs';exit 2;; esac;;
   --no-start) no_start=true;;
   *) echo "Unknown option: $1";exit 2;;
 esac
 shift
done
compose=(compose -p "$project" -f compose.yaml)
if "$storage"; then compose+=(-f compose.storage.yaml);fi
case "$nas" in
 bind) compose+=(-f compose.nas.yaml);;
 smb) compose+=(-f compose.nas-smb.yaml);;
 nfs) compose+=(-f compose.nas-nfs.yaml);;
esac
keys=(app_state jellyfin_config jellyfin_cache sonarr_config radarr_config prowlarr_config bazarr_config qbittorrent_config seerr_config)
docker "${compose[@]}" config --quiet
printf '%s\n' 'This resets HomeFlix service accounts, API keys, settings, setup progress and watch history.' 'Keep overlay flags consistent with the prior deployment.' 'Git repository, .env, NAS volumes and host media folders are preserved.'
printf 'Compose options: %s\n' "${compose[*]}"
phrase=RESET
if "$wipe_media";then
 keys+=(data)
 phrase='RESET AND DELETE MEDIA'
 printf '%s\n' 'WARNING: the HomeFlix Docker data volume (downloaded media and downloads) will be permanently deleted.'
else
 printf '%s\n' 'The HomeFlix Docker data volume is preserved.'
fi
read -r -p "Type $phrase to continue: " answer
if [[ "$answer" != "$phrase" ]];then echo 'Cancelled. Nothing was changed.';exit 0;fi
docker "${compose[@]}" down --remove-orphans
for key in "${keys[@]}";do
 expected="${project}_${key}"
 names=$(docker volume ls --filter "label=com.docker.compose.project=$project" --filter "label=com.docker.compose.volume=$key" --format '{{.Name}}')
 if grep -Fxq -- "$expected" <<< "$names";then
    docker volume rm "$expected"
 else
    echo "Absent or not managed by HomeFlix: $expected (skipped)"
 fi
done
if ! "$no_start";then
 docker "${compose[@]}" up -d --build
 docker "${compose[@]}" ps
fi
echo 'Reset complete. Open http://localhost:8080 after starting.'
