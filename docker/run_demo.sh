#!/usr/bin/env bash
# Runs the headless MATS-Gym demo: CARLA 0.9.15 server (GPU, -RenderOffScreen, -quality-level=Low,
# t.MaxFPS 20, --cpus=3) in one container + the mats_gym client image in another, on a private network.
#
# CARLA 0.9.15 with -quality-level=Low segfaults (signal 11) on a second client.load_world() to a
# different town, so a fresh server is started per map group: [scenic: Town05] and [srunner,replay: Town04].
#
# Usage: docker/run_demo.sh [extra docker-run args for the client, e.g. -e DEMO_EPISODES=3]
# Prints "[demo] RESULT: PASS|FAIL" and exits 0 on PASS.
set -u
IMG=${IMG:-osrr/autonomousdrivingexaminer__mats-gym:demo}
CARLA_IMG=${CARLA_IMG:-carlasim/carla:0.9.15}
QUALITY=${QUALITY:-Low}
GROUPS_TO_RUN=${GROUPS_TO_RUN:-"scenic srunner,replay"}
NET=osrr_matsgym_net
SRV=osrr_matsgym_carla
CLI=osrr_matsgym

stop_server() { docker stop "$SRV" >/dev/null 2>&1; docker stop "$CLI" >/dev/null 2>&1; sleep 2; }
cleanup() { stop_server; docker network rm "$NET" >/dev/null 2>&1; }
trap cleanup EXIT
stop_server
docker network create "$NET" >/dev/null 2>&1

start_server() {
  echo "[run_demo] starting CARLA server ($CARLA_IMG, quality $QUALITY)"
  docker run -d --rm --name "$SRV" --network "$NET" --cpus=3 --gpus all \
    -e NVIDIA_DRIVER_CAPABILITIES=all "$CARLA_IMG" \
    bash -c "./CarlaUE4.sh -RenderOffScreen -nosound -quality-level=$QUALITY -carla-rpc-port=2000 -ExecCmds=\"t.MaxFPS 20\"" >/dev/null
  for i in $(seq 1 60); do
    if docker run --rm --network "$NET" --cpus=1 "$IMG" \
         python -c "import carla; c=carla.Client('$SRV',2000); c.set_timeout(5); c.get_server_version()" >/dev/null 2>&1; then
      echo "[run_demo] CARLA ready after ~$((i*5))s"; return 0
    fi
    sleep 5
  done
  echo "[run_demo] CARLA did not come up"; return 1
}

overall=0
summary=""
for grp in $GROUPS_TO_RUN; do
  start_server || { overall=1; summary="$summary $grp=server_fail"; stop_server; continue; }
  docker run --rm --name "$CLI" --network "$NET" --cpus=3 \
    -e CARLA_HOST="$SRV" -e CARLA_PORT=2000 -e DEMO_PARTS="$grp" "$@" "$IMG" python docker/demo/demo.py
  rc=$?
  [ $rc -eq 0 ] && summary="$summary $grp=ok" || { summary="$summary $grp=FAIL"; overall=1; }
  stop_server
done
if [ $overall -eq 0 ]; then echo "[demo] RESULT: PASS ($summary )"; else echo "[demo] RESULT: FAIL ($summary )"; fi
exit $overall
