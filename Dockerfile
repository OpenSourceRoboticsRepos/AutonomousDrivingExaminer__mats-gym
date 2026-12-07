# MATS-Gym (ICRA 2025, "Scenario-Based Curriculum Generation for Multi-Agent Driving")
# CARLA *client* image (Python 3.10): mats_gym + Scenic + scenario_runner/leaderboard forks + carla 0.9.15 PythonAPI.
# The CARLA server runs in a separate container (carlasim/carla:0.9.15); docker/run_demo.sh starts both.
#
# Build (from the repo root):
#   docker build --progress=plain -t osrr/autonomousdrivingexaminer__mats-gym:demo .
# Run the demo (starts CARLA headless on the GPU in osrr_matsgym_carla, runs the client, cleans up):
#   docker/run_demo.sh            # prints "[demo] RESULT: PASS|FAIL"
#
# Fixes vs. requirements.txt:
#   * Debian bullseye security repo now 404s (EOL) -> python:3.10-slim-bookworm base.
#   * README says Python 3.8, but mats_gym/envs/adapters/route_scenario_env.py uses builtin generics
#     (tuple[...]) at class level -> Python >= 3.9 needed; 3.10 used (carla 0.9.15 has a cp310 wheel).
#   * Pinned forks: srunner leaderboard-2.0 @61524f2, leaderboard @055d75a (HEADs on 2026-12-07).
#   * CARLA 0.9.15 at -quality-level=Low segfaults on a 2nd load_world() to another town, so
#     run_demo.sh starts one fresh server per town.
#   * Scenic branch "serialization" no longer exists upstream; it was merged into Scenic main on
#     2023-03-13 (commit 9efcf9fd, version 2.1.0b4, before the 3.0 rewrite). We pin that commit.
FROM python:3.10-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 SDL_VIDEODRIVER=dummy
RUN apt-get update && apt-get install -y --no-install-recommends \
        git libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 \
        libjpeg62-turbo libpng16-16 libtiff6 libgeos-dev netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --upgrade "pip<24" "setuptools<70" wheel
RUN pip install carla==0.9.15 \
    "scenic @ git+https://github.com/BerkeleyLearnVerify/Scenic.git@9efcf9fdf5ed20be3e13a219618b8b627519dc44" \
    "srunner @ git+https://github.com/AutonomousDrivingExaminer/scenario_runner.git@61524f2b1f55234d78fc4bf200bab0d2e9d4dc91" \
    "leaderboard @ git+https://github.com/AutonomousDrivingExaminer/leaderboard.git@055d75a12d0f337a064c8cf89f224a637fa671cb" \
    "filelock==3.0.12" opencv-python-headless "gymnasium<1" pygame "networkx>=2.3" pettingzoo multiprocess docker optree pytest

WORKDIR /mats-gym
COPY . /mats-gym
# install mats_gym itself without re-resolving the (already installed) requirements
RUN pip install --no-deps -e . && python -c "import mats_gym, scenic, srunner, carla; print('imports ok')"
ENV PYTHONPATH=/mats-gym
# Default CMD expects a reachable CARLA server (CARLA_HOST/CARLA_PORT); use docker/run_demo.sh for the full demo.
CMD ["python", "docker/demo/demo.py"]
