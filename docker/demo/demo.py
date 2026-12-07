"""Headless MATS-Gym demo (replication helper, not part of upstream).

Requires a CARLA 0.9.15 server reachable at $CARLA_HOST:$CARLA_PORT (docker/run_demo.sh starts one).

Parts (each prints a [demo] summary line):
  1. ScenicEnv: samples scenes from scenarios/scenic/carla_challenge_08.scenic (Town05, unprotected left turn,
     multi-agent "sut" + "adv"), runs episodes with the random throttle/steer policy of examples/03.
  2. ScenarioRunnerEnv: CutIn scenario (Town04) from scenarios/scenario-runner/CutIn.xml (examples/02).
  3. Determinism / replay (examples/06): seeded CutIn episode run twice with the same action sequence,
     then ReplayWrapper replays the first N frames of the recorded episode and the state at frame N is compared.
"""
import logging
import os
import sys
import time

import carla
import numpy as np

import mats_gym
from mats_gym.wrappers import ReplayWrapper

HOST = os.environ.get("CARLA_HOST", "localhost")
PORT = int(os.environ.get("CARLA_PORT", "2000"))
MAX_STEPS = int(os.environ.get("DEMO_MAX_STEPS", "300"))
EPISODES = int(os.environ.get("DEMO_EPISODES", "2"))
TM_PORT = int(os.environ.get("TM_PORT", "8000"))


def random_policy(rng):
    return np.array([0.5 + rng.random() / 2, rng.random() - 0.5, 0.0])


def run_episode(env, policy_fn, max_steps):
    # always_reload_world=False: see part_replay (reload_world + seeded TM can hang CARLA 0.9.15);
    # the town is still loaded when it differs, and all actors are destroyed on every reset.
    obs, info = env.reset(options={"always_reload_world": False})
    steps, t0 = 0, time.time()
    done = False
    traj = []
    while not done and steps < max_steps:
        actions = {agent: policy_fn(agent, steps) for agent in env.agents}
        obs, reward, term, trunc, info = env.step(actions)
        traj.append({a: obs[a]["location"].copy() for a in env.agents})
        done = all(term.values())
        steps += 1
    wall = time.time() - t0
    events = {a: [e["event"] for e in info.get(a, {}).get("events", [])] for a in env.agents}
    return steps, done, wall, events, reward, traj


def part_scenic(client):
    from scenic.domains.driving.roads import ManeuverType

    rng = np.random.default_rng(0)
    env = mats_gym.scenic_env(
        client=client,
        scenario_specification="scenarios/scenic/carla_challenge_08.scenic",
        scenes_per_scenario=EPISODES,
        agent_name_prefixes=["sut", "adv"],
        render_mode=None,
        seed=0,
        traffic_manager_port=TM_PORT,
        params={
            "MANEUVER_TYPE": ManeuverType.LEFT_TURN.value,
            "NPC_MANEUVER_CONFLICT_ONLY": True,
            "NPC_PARAMS": {"ignore_traffic_lights": False, "ignore_vehicles": False, "target_speed": 30},
            "NUM_NPCS": 1,
        },
    )
    ok = 0
    for ep in range(EPISODES):
        steps, done, wall, events, reward, traj = run_episode(
            env, lambda a, t: random_policy(rng), MAX_STEPS)
        dist = {a: float(np.linalg.norm(traj[-1][a] - traj[0][a])) for a in traj[0]}
        print(f"[demo] scenic ep{ep}: agents={sorted(traj[0])} steps={steps} terminated={done} "
              f"wall={wall:.1f}s ({steps * 0.05 / wall:.2f}x realtime) displacement_m="
              + ",".join(f"{a}:{d:.1f}" for a, d in dist.items())
              + f" events={events} reward={reward}", flush=True)
        if steps > 0 and len(traj[0]) >= 2 and max(dist.values()) > 1.0:
            ok += 1
    env.close()
    return ok == EPISODES


def part_srunner(client):
    rng = np.random.default_rng(1)
    env = mats_gym.srunner_env(
        client=client,
        scenario_name="CutInFrom_left_Lane",
        config_file="scenarios/scenario-runner/CutIn.xml",
        render_mode=None,
        timeout=10,
        traffic_manager_port=TM_PORT,
    )
    steps, done, wall, events, reward, traj = run_episode(env, lambda a, t: random_policy(rng), MAX_STEPS)
    d = {a: float(np.linalg.norm(traj[-1][a] - traj[0][a])) for a in traj[0]}
    print(f"[demo] srunner CutIn: agents={sorted(traj[0])} steps={steps} terminated={done} wall={wall:.1f}s "
          f"displacement_m={d} events={events} reward={reward}", flush=True)
    env.close()
    return steps > 0 and max(d.values()) > 1.0


def part_replay(client):
    n_steps, n_replay = 160, 100
    env = mats_gym.srunner_env(
        client=client,
        seed=42,
        scenario_name="CutInFrom_left_Lane",
        config_file="scenarios/scenario-runner/CutIn.xml",
        render_mode=None,
        timeout=10,
        traffic_manager_port=TM_PORT,
    )
    env = ReplayWrapper(env)

    def ctrl(t):
        return np.array([0.75, 0.15 * np.sin(t / 15.0), 0.0])

    def rollout(policy, replay=None):
        # always_reload_world=False: with a seeded traffic manager, client.reload_world() in synchronous mode
        # hangs the next tick on CARLA 0.9.15 (60 s timeout); all actors are destroyed on reset anyway.
        opts = {"always_reload_world": False}
        if replay:
            opts["replay"] = {"num_frames": replay}
        obs, info = env.reset(seed=42, options=opts)
        locs = []
        for t in range(n_steps):
            if replay and t < replay:
                actions = {}
            else:
                actions = {a: policy(t) for a in env.agents}
            obs, rew, term, trunc, info = env.step(actions)
            locs.append({a: obs[a]["location"].copy() for a in env.agents})
            if all(term.values()):
                break
        return locs

    run_a = rollout(ctrl)  # recorded episode
    run_b = rollout(ctrl)  # same seed, same actions -> should reproduce run_a
    run_c = rollout(lambda t: np.array([0.0, 0.0, 1.0]), replay=n_replay)  # replay 100 frames, then brake
    n = min(len(run_a), len(run_b))
    agents = list(run_a[0])
    dev_ab = max(float(np.linalg.norm(run_a[i][a] - run_b[i][a])) for i in range(n) for a in agents)
    k = min(n_replay, len(run_a), len(run_c)) - 1
    dev_replay = max(float(np.linalg.norm(run_a[k][a] - run_c[k][a])) for a in agents)
    diverge = max(float(np.linalg.norm(run_a[-1][a] - run_c[-1][a])) for a in agents) if len(run_c) == len(run_a) else float("nan")
    print(f"[demo] determinism: steps={n} max |pos(run1)-pos(run2)|={dev_ab:.4f} m over all agents/frames", flush=True)
    print(f"[demo] replay: frame {k}: max |pos(orig)-pos(replayed)|={dev_replay:.4f} m; "
          f"after switching to braking policy, final-frame difference={diverge:.2f} m", flush=True)
    env.close()
    return dev_ab < 0.5 and dev_replay < 0.5


PARTS = {"scenic": part_scenic, "srunner": part_srunner, "replay": part_replay}


def run_part(name):
    """Runs one part in this process (each part gets a fresh process, as the upstream examples do:
    a second env in the same process after env.close() hangs on world.tick())."""
    logging.basicConfig(level=os.environ.get("LOGLEVEL", "WARNING"),
                        format="%(asctime)s - %(filename)s - [%(levelname)s] - %(message)s")
    client = carla.Client(HOST, PORT)
    client.set_timeout(60.0)
    # start from asynchronous mode so the env's reload logic does not wait for a stale sync client
    world = client.get_world()
    settings = world.get_settings()
    settings.synchronous_mode = False
    settings.fixed_delta_seconds = None
    world.apply_settings(settings)
    ok = bool(PARTS[name](client))
    sys.exit(0 if ok else 1)


def main():
    import subprocess
    client = carla.Client(HOST, PORT)
    client.set_timeout(60.0)
    print(f"[demo] connected to CARLA server {client.get_server_version()} at {HOST}:{PORT}", flush=True)
    results = {}
    selected = os.environ.get("DEMO_PARTS", ",".join(PARTS)).split(",")
    for name in PARTS:
        if name not in selected:
            continue
        t0 = time.time()
        try:
            rc = subprocess.run([sys.executable, __file__, "--part", name], timeout=900).returncode
        except subprocess.TimeoutExpired:
            rc = -1
        results[name] = rc == 0
        print(f"[demo] part {name}: {'ok' if results[name] else 'FAILED (rc=%s)' % rc} ({time.time() - t0:.0f}s)", flush=True)
    ok = all(results.values()) and len(results) > 0
    print(f"[demo] group result ({','.join(results)}): {'PASS' if ok else 'FAIL'} {results}", flush=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--part":
        run_part(sys.argv[2])
    else:
        main()
