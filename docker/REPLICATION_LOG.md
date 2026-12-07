---
venue: ICRA
year: 2025
repo: AutonomousDrivingExaminer__mats-gym
url: https://github.com/AutonomousDrivingExaminer/mats-gym
commit: ab845c4
paper: Scenario-Based Curriculum Generation for Multi-Agent Driving
languages: Python
ros: none
upstream_docker: none
replication_files: CLAUDE.md, Dockerfile, docker/run_demo.sh, docker/demo/demo.py
base_image: python:3.10-slim-bookworm (client) + carlasim/carla:0.9.15 (server)
gpu_required: "yes"
data: "downloaded carlasim/carla:0.9.15 image (21 GB, maps included); scenarios bundled"
demo: "CARLA 0.9.15 headless server + mats_gym client: 2 Scenic multi-agent episodes (Town05 left turn, sut+2 adv), ScenarioRunner CutIn episode (Town04), determinism and replay check"
run_command: docker build -t osrr/autonomousdrivingexaminer__mats-gym:demo . && docker/run_demo.sh
result: partial
result_detail: "MATS-Gym env runs: Scenic 2x200 steps with 3 agents (events, leaderboard-style scores), CutIn 200 steps, same-seed rerun max deviation 0.019 m, replay of 100 frames 0.000 m; paper's curriculum RL training not in this repo (training out of scope)"
fixes: "Scenic serialization branch deleted -> pinned merged commit 9efcf9fd (2.1.0b4); Python 3.8 -> 3.10 (builtin generics); Debian bullseye-security 404 -> bookworm base; CARLA Low quality segfaults on 2nd load_world -> one server per town; reload_world with seeded TM hangs -> always_reload_world=False"
image_size: 1.35 GB (client) + 21.1 GB (CARLA server)
build_minutes: 6
work_minutes: 50
date: "2026-12-07"
---

## Summary

MATS-Gym is the PettingZoo multi-agent CARLA environment underlying the ICRA 2025 paper. Containerised as a
CARLA client image plus the official `carlasim/carla:0.9.15` server (GPU, off-screen, `-quality-level=Low`).
A headless demo runs Scenic multi-agent scenarios, a ScenarioRunner scenario and the replay/determinism
feature, and prints `[demo] RESULT: PASS`. The paper's contribution itself (scenario-based dual-curriculum
RL training of driving agents) is not in this repository: it lives in
`AutonomousDrivingExaminer/scenario-based-curriculum-design` (`training/train_plr.py`), which is RL training
and therefore out of scope. No released policies exist, so none of the paper's numbers can be compared.
Result: **partial** (the framework works; the paper's experiments are not reproducible from this repo).

## Repository

- `mats_gym/envs/base_env.py`: `BaseScenarioEnv` (PettingZoo parallel API) builds a ScenarioRunner
  `BasicScenario` per reset, ticks CARLA synchronously (0.05 s), applies `[throttle, steer, brake]` per agent,
  returns obs, traffic events and a leaderboard-style score.
- Adapters: Scenic (`scenic_env`), ScenarioRunner XML (`srunner_env`), OpenSCENARIO, leaderboard routes.
- Wrappers: replay (CARLA recorder + recorded controls), meta-actions, birdview, road graph, tasks/rewards.
- `examples/01..14`: usage examples (pygame windows, `render_mode="human"`). `tests/` start their own CARLA
  containers and are mostly `@unittest.skip` upstream.
- Last commit 2024-07-03. No Dockerfile upstream.

## Steps

1. Read README/requirements. Deps: `carla==0.9.15`, Scenic `@serialization` branch, forks of
   `scenario_runner@leaderboard-2.0` and `leaderboard`. Found the companion paper-code repo
   (`scenario-based-curriculum-design`): only training code (PLR curriculum) -> out of scope.
2. Scenic `serialization` branch no longer exists (`git ls-remote` shows nothing). Scenic 3.x is
   incompatible (its `Simulation.__init__` runs the whole simulation; mats_gym steps it manually) and 2.1.0
   lacks `initializeReplay`/`sceneFromBytes`. GitHub commit history of `src/scenic/core/simulators.py` shows
   the branch was merged into main on 2023-03-13 (`9efcf9fd`, 2.1.0b4, with
   `initializeReplay(replay, enableReplay, enableDivergenceCheck, allowPickle)` and the 7-argument
   `CarlaSimulation`) -> pinned that commit.
3. First build on `python:3.8-slim-bullseye`: apt failed, `404 Not Found` on `bullseye-security` packages
   (bullseye EOL) -> `python:3.8-slim-bookworm`.
4. `import mats_gym` failed on Python 3.8:
   `route_scenario_env.py ... -> tuple[dict[AgentID, ObsType], ...]  TypeError: 'type' object is not subscriptable`
   (README says 3.8 but code needs >= 3.9) -> Python 3.10 (carla 0.9.15 has a cp310 wheel). Build then OK (~6 min).
5. Wrote `docker/demo/demo.py` and `docker/run_demo.sh` (private docker network, server
   `--gpus all --cpus=3 -RenderOffScreen -nosound -quality-level=Low -ExecCmds="t.MaxFPS 20"`, client `--cpus=3`).
   First Scenic run passed.
6. Second env in the same process (CutIn after Scenic) timed out in `world.tick()`; each demo part now runs
   in its own process (as the upstream examples do).
7. CutIn after Scenic still failed: the CARLA server died. Isolated: with `-quality-level=Low`,
   `load_world('Town05')` then `load_world('Town04')` -> `Signal 11 caught ... Segmentation fault` (exit 139);
   at the default Epic quality the same sequence works. Kept Low quality (GPU temperature) and made
   `run_demo.sh` start a fresh server per town group (`scenic` on Town05, `srunner,replay` on Town04).
8. Replay part (seeded, as `examples/06`) hung 60 s on the second reset: `client.reload_world()` followed by
   seeding the synchronous traffic manager -> `TimeoutException`. Same flaky hang seen once on the 2nd Scenic
   episode (seed set). Fix in the demo (no upstream change): `reset(options={"always_reload_world": False})`
   (upstream option; the town is still loaded when it changes and all actors are destroyed on every reset).
   Two consecutive full runs then passed.
9. GPU: idle CARLA at Low quality draws ~114 W / 85-90 % util (the FPS cap does not seem to take effect
   while it free-runs before a client connects); during the synchronous demo it only ticks on client request.
   Max temperature observed 45 C. Host load 1.3-2.9 during runs.

## Result

`docker/run_demo.sh` (83 s wall, load average ~1.3-1.8):

```
[run_demo] starting CARLA server (carlasim/carla:0.9.15, quality Low)
[run_demo] CARLA ready after ~10s
[demo] connected to CARLA server 0.9.15 at osrr_matsgym_carla:2000
[demo] scenic ep0: agents=['adv_1', 'adv_2', 'sut'] steps=200 terminated=True wall=1.4s (7.18x realtime) displacement_m=sut:51.7,adv_1:67.4,adv_2:39.0 events={'sut': ['COLLISION_STATIC', 'ON_SIDEWALK_INFRACTION', 'ON_SIDEWALK_INFRACTION', 'WRONG_WAY_INFRACTION'], 'adv_1': [...], 'adv_2': [...]} reward={'sut': 0.65, 'adv_1': 0.455, 'adv_2': 0.65}
[demo] scenic ep1: agents=['adv_1', 'adv_2', 'sut'] steps=200 terminated=True wall=1.0s (10.16x realtime) displacement_m=sut:44.0,adv_1:65.0,adv_2:40.5 events={'sut': ['COLLISION_VEHICLE'], ...} reward={'sut': 0.6, 'adv_1': 0.65, 'adv_2': 0.6}
[demo] part scenic: ok (17s)
[run_demo] starting CARLA server (carlasim/carla:0.9.15, quality Low)
[demo] srunner CutIn: agents=['hero'] steps=200 terminated=True wall=1.3s displacement_m={'hero': 122.59} events={'hero': ['COLLISION_VEHICLE']} reward={'hero': 0.6}
[demo] part srunner: ok (5s)
[demo] determinism: steps=160 max |pos(run1)-pos(run2)|=0.0187 m over all agents/frames
[demo] replay: frame 99: max |pos(orig)-pos(replayed)|=0.0000 m; after switching to braking policy, final-frame difference=2.87 m
[demo] part replay: ok (8s)
[demo] RESULT: PASS ( scenic=ok srunner,replay=ok )
```

The agents use the random throttle/steer policy of the upstream examples, hence the infractions; the
scores are the env's leaderboard-style evaluation at episode end. Scenic episodes end at the scenario's own
termination (200 steps = 10 s).

## How to reproduce

```
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/AutonomousDrivingExaminer__mats-gym.git
cd AutonomousDrivingExaminer__mats-gym
docker pull carlasim/carla:0.9.15          # ~21 GB
docker build --progress=plain -t osrr/autonomousdrivingexaminer__mats-gym:demo .
docker/run_demo.sh                          # needs an NVIDIA GPU + nvidia-container-toolkit
# options: -e DEMO_EPISODES=3 -e DEMO_MAX_STEPS=300 (passed to the client), QUALITY=Epic docker/run_demo.sh
```

## Limitations / notes

- The paper's method (scenario-based curriculum generation / PLR-style training of multi-agent driving
  policies) and its results are not in this repository (separate `scenario-based-curriculum-design` repo,
  training only, no released policies), so no comparison with the paper's tables or baselines was possible.
- Python-version, Scenic-commit and fork pins are reconstructions; forks pinned to their 2026-12-07 HEADs.
- CARLA 0.9.15 issues worked around in the demo scripts, not in upstream code: segfault on map change at
  Low quality; hang on `reload_world` with a seeded synchronous traffic manager.
- In the CutIn scenario the ego shows up as `hero` although the XML sets `role_name="sut"`.
- Examples that open pygame windows (`render_mode="human"`) and the camera/birdview wrappers were not run.
- A CPU-only path: CARLA can run with `-nullrhi` (no rendering) since the demo uses no camera sensors, but
  this was not tested; the documented path uses the GPU.
