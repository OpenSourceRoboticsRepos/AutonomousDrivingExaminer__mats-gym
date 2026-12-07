# CLAUDE.md

## What this is

MATS-Gym (Multi-Agent Traffic Scenario Gym): a PettingZoo (parallel API) multi-agent environment on top of
CARLA 0.9.15 and ScenarioRunner. It is the simulation framework used by the ICRA 2025 paper
"Scenario-Based Curriculum Generation for Multi-Agent Driving". The paper's curriculum/RL training code
(PLR-style dual curriculum design) is **not** in this repo; it lives in
`AutonomousDrivingExaminer/scenario-based-curriculum-design` (training only).

Scenarios can come from:
- Scenic programs (`scenarios/scenic/*.scenic`) via `mats_gym.scenic_env` (`envs/adapters/scenic_env.py`)
- ScenarioRunner XML configs (`scenarios/scenario-runner/*.xml`) via `mats_gym.srunner_env`
- OpenSCENARIO (`scenarios/open_scenario/*.xosc`) via `mats_gym.openscenario_env`
- CARLA leaderboard routes (`scenarios/routes`) via `mats_gym.route_scenario_env`

## Build / install

`pip install -e .` with Python >= 3.9 (README says 3.8, but `route_scenario_env.py` uses `tuple[...]` at class level; the Docker image uses 3.10) and the deps in `requirements.txt`. Note: the Scenic branch `serialization`
named in `requirements.txt` no longer exists; it was merged into Scenic main at commit
`9efcf9fdf5ed20be3e13a219618b8b627519dc44` (2.1.0b4, pre-3.0). Scenic 3.x is NOT compatible
(`Simulation.__init__` there runs the whole simulation).

A CARLA 0.9.15 server must be running (`scripts/start-carla*.sh` use `carlasim/carla:0.9.15`).

## Run

- Examples: `PYTHONPATH=. python examples/0X_*.py` (most use `render_mode="human"`, i.e. a pygame window).
- Tests (`tests/`) start a CARLA docker container themselves (docker-in-docker) and most are skipped upstream.

## Architecture

- `mats_gym/envs/base_env.py` `BaseScenarioEnv`: builds a ScenarioRunner `BasicScenario` per reset, ticks the
  world synchronously (timestep 0.05 s), applies `carla.VehicleControl` actions `[throttle, steer, brake]` per agent,
  returns obs (location/rotation/velocity/speed + sensors), criteria events, and a leaderboard-style score at the end.
- `mats_gym/scenarios/scenic_scenario.py`: wraps a Scenic `CarlaSimulation` as a py_trees behaviour so Scenic
  behaviours run step-by-step inside ScenarioRunner.
- `mats_gym/wrappers/`: replay (CARLA recorder + recorded controls), meta-actions, birdview / road-graph obs,
  task/reward wrappers, autonomous-agent wrapper, vectorisation.
- `agents/`: CARLA navigation agents (BasicAgent, BehaviorAgent) used by Scenic scenarios.

## Docker (replication)

- `Dockerfile` (root): CARLA client image (python:3.10-slim-bookworm + pinned Scenic/srunner/leaderboard forks).
- `docker/run_demo.sh`: starts `carlasim/carla:0.9.15` headless on the GPU (`-RenderOffScreen -quality-level=Low`,
  `t.MaxFPS 20`, `--cpus=3`) on a private network, then runs `docker/demo/demo.py` in the client image
  (one fresh server per town, because CARLA 0.9.15 at quality Low segfaults on a second `load_world` to another town):
  Scenic multi-agent episodes, ScenarioRunner CutIn episode, determinism + replay check. Ends with
  `[demo] RESULT: PASS|FAIL`.

```
docker build --progress=plain -t osrr/autonomousdrivingexaminer__mats-gym:demo .
docker/run_demo.sh
```
