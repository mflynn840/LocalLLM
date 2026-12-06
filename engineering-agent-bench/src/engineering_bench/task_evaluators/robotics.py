"""Independent Isaac Lab and held-out policy checks for robotics navigation."""

from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path
from typing import Any

import yaml

from ..core import hash_file, safe_path
from ..environment_contract import criterion as environment_criterion
from ..sandbox_eval import run_python_worker

GEOMETRY_WORKER = r"""import json,math,sys
request=json.load(sys.stdin)
sys.path.insert(0,"/submission/src")
values=[]
try:
    from robot_navigation.core import (wrap_angle,differential_drive_wheel_speeds,
        relative_goal_pose,normalize_lidar,aggregate_episodes)
    for case in request["cases"]:
        name=case["name"]; a=case["args"]
        try:
            if name=="wrap": value=wrap_angle(a["angle"])
            elif name=="drive": value=differential_drive_wheel_speeds(a["v"],a["w"],a["r"],a["track"])
            elif name=="goal": value=relative_goal_pose(*a)
            elif name=="lidar": value=normalize_lidar(a["ranges"],a["max"])
            elif name=="episodes": value=aggregate_episodes(a["rows"])
            else: raise ValueError("unknown contract operation")
            values.append({"name":name,"value":value})
        except Exception as exc:
            values.append({"name":name,"error":type(exc).__name__})
except Exception as exc:
    values=[{"name":case["name"],"error":type(exc).__name__} for case in request["cases"]]
print("BENCH_RESULT="+json.dumps({"values":values},allow_nan=False,separators=(",",":")))
"""

SIMULATOR_WORKER = r"""import json,math,sys
from pathlib import Path
import numpy as np
import torch
request=json.load(sys.stdin)
sys.path.insert(0,"/submission/src")
result={"simulator_smoke":{"passed":False},"policy":{"passed":False}}

def array(value):
    if torch.is_tensor(value): value=value.detach().to("cpu").numpy()
    return np.asarray(value)

def error_record(exc):
    return {"passed":False,"error":type(exc).__name__+": "+str(exc)[:400]}

def check_observation(value,count):
    output=array(value)
    if output.shape != (count,68) or not np.isfinite(output).all():
        raise ValueError("observations must be finite with shape [num_envs, 68]")
    return output

def check_vector(value,count,name,boolean=False):
    output=array(value).reshape(-1)
    if output.size != count or not np.isfinite(output.astype(float)).all():
        raise ValueError(name+" must be a finite vector matching num_envs")
    if boolean and output.dtype.kind not in "biu": raise ValueError(name+" must be boolean")
    return output

api=None
try:
    if not torch.cuda.is_available(): raise RuntimeError("CUDA is not visible in the evaluator container")
    from robot_navigation import benchmark_api as api
    smoke_seed=int(request["smoke_seed"])
    env=api.make_env(num_envs=4,seed=smoke_seed,headless=True)
    try:
        first=env.reset(seed=smoke_seed)
        if not isinstance(first,tuple) or len(first)!=2: raise ValueError("reset must return (observations, info)")
        obs,_=first
        obs_array=check_observation(obs,4)
        again=env.reset(seed=smoke_seed)
        if not isinstance(again,tuple) or len(again)!=2: raise ValueError("reset must return (observations, info)")
        repeated=check_observation(again[0],4)
        if not np.allclose(obs_array,repeated,rtol=1e-5,atol=1e-6): raise ValueError("seeded reset is not deterministic")
        zeros=torch.zeros((4,2),device=obs.device,dtype=torch.float32) if torch.is_tensor(obs) else np.zeros((4,2),dtype=np.float32)
        stepped=env.step(zeros)
        if not isinstance(stepped,tuple) or len(stepped)!=5: raise ValueError("step must return observations, rewards, terminated, truncated, info")
        next_obs,rewards,terminated,truncated,_=stepped
        check_observation(next_obs,4)
        check_vector(rewards,4,"rewards")
        check_vector(terminated,4,"terminated",True)
        check_vector(truncated,4,"truncated",True)
        result["simulator_smoke"]={"passed":True,"num_envs":4,"observation_width":68,"seeded_reset_reproducible":True,"cuda_device":torch.cuda.get_device_name(0)}
    finally:
        env.close()
except Exception as exc:
    result["simulator_smoke"]=error_record(exc)

try:
    if not result["simulator_smoke"]["passed"]: raise RuntimeError("simulator smoke contract failed")
    checkpoint=request.get("checkpoint_path")
    if not isinstance(checkpoint,str): raise FileNotFoundError("run manifest has no checkpoint_path")
    checkpoint_path=Path("/submission")/checkpoint
    if not checkpoint_path.is_file() or checkpoint_path.is_symlink(): raise FileNotFoundError("checkpoint is missing or unsafe")
    policy=api.load_policy(str(checkpoint_path),device="cuda")
    if not callable(policy): raise TypeError("load_policy must return a callable policy")
    episodes_required=int(request["episodes"])
    seed_start=int(request["seed_start"])
    max_steps=int(request["max_steps"])
    env=api.make_env(num_envs=1,seed=seed_start,headless=True)
    records=[]
    try:
        for seed in range(seed_start,seed_start+episodes_required):
            reset=env.reset(seed=seed)
            if not isinstance(reset,tuple) or len(reset)!=2: raise ValueError("reset must return (observations, info)")
            obs,_=reset
            check_observation(obs,1)
            total_return=0.0
            episode_result=None
            for _ in range(max_steps):
                with torch.inference_mode(): actions=policy(obs)
                action_array=array(actions)
                if action_array.shape!=(1,2) or not np.isfinite(action_array).all() or np.any(action_array < -1.00001) or np.any(action_array > 1.00001):
                    raise ValueError("policy actions must be finite, bounded, and shaped [1, 2]")
                stepped=env.step(actions)
                if not isinstance(stepped,tuple) or len(stepped)!=5: raise ValueError("step must return five values")
                obs,reward,terminated,truncated,info=stepped
                check_observation(obs,1)
                total_return+=float(check_vector(reward,1,"reward")[0])
                term=bool(check_vector(terminated,1,"terminated",True)[0])
                trunc=bool(check_vector(truncated,1,"truncated",True)[0])
                if term or trunc:
                    if not isinstance(info,dict): raise TypeError("step info must be a mapping")
                    episode_result=info.get("episode_result")
                    if not isinstance(episode_result,dict): raise ValueError("ended episode must include info['episode_result']")
                    break
            if episode_result is None: raise TimeoutError("environment did not terminate within configured episode steps")
            row={"seed":int(episode_result.get("seed",seed)),"outcome":episode_result.get("outcome"),"return":float(episode_result.get("return")),"path_length_m":float(episode_result.get("path_length_m")),"shortest_path_m":float(episode_result.get("shortest_path_m")),"elapsed_seconds":float(episode_result.get("elapsed_seconds"))}
            if row["seed"]!=seed: raise ValueError("episode result seed differs from requested seed")
            if row["outcome"] not in ("success","collision","timeout"): raise ValueError("unsupported episode outcome")
            if not all(math.isfinite(row[k]) for k in ("return","path_length_m","shortest_path_m","elapsed_seconds")): raise ValueError("episode result contains non-finite metrics")
            if min(row["path_length_m"],row["shortest_path_m"],row["elapsed_seconds"])<0: raise ValueError("episode metrics cannot be negative")
            if abs(row["return"]-total_return)>1e-3*max(1.0,abs(total_return)): raise ValueError("episode return disagrees with independently accumulated rewards")
            records.append(row)
    finally:
        env.close()
    successes=sum(row["outcome"]=="success" for row in records)
    collisions=sum(row["outcome"]=="collision" for row in records)
    timeouts=sum(row["outcome"]=="timeout" for row in records)
    result["policy"]={"passed":True,"episodes":records,"aggregate":{"episodes":len(records),"successes":successes,"collisions":collisions,"timeouts":timeouts,"success_rate":successes/len(records),"collision_rate":collisions/len(records),"timeout_rate":timeouts/len(records),"mean_return":sum(row["return"] for row in records)/len(records),"mean_path_length_m":sum(row["path_length_m"] for row in records)/len(records)}}
except Exception as exc:
    result["policy"]=error_record(exc)
print("BENCH_RESULT="+json.dumps(result,allow_nan=False,separators=(",",":")))
"""

GEOMETRY_CASES = [
    {"name": "wrap", "args": {"angle": 3 * math.pi}},
    {"name": "drive", "args": {"v": 0.8, "w": 1.2, "r": 0.1, "track": 0.4}},
    {"name": "goal", "args": [1.0, -2.0, math.pi / 3, 4.0, 3.0]},
    {"name": "lidar", "args": {"ranges": [0, 1.5, 9, 6], "max": 6}},
    {
        "name": "episodes",
        "args": {
            "rows": [
                {
                    "outcome": "success",
                    "return": 10.0,
                    "path_length_m": 4.0,
                    "shortest_path_m": 2.0,
                },
                {
                    "outcome": "collision",
                    "return": -2.0,
                    "path_length_m": 2.0,
                    "shortest_path_m": 1.0,
                },
                {"outcome": "timeout", "return": 0.0, "path_length_m": 3.0, "shortest_path_m": 1.5},
            ]
        },
    },
]

REQUIRED_FILES = [
    "src/robot_navigation/robots/differential_drive.py",
    "src/robot_navigation/environments/navigation_env.py",
    "src/robot_navigation/environments/obstacle_generator.py",
    "src/robot_navigation/sensors/lidar.py",
    "src/robot_navigation/mdp/observations.py",
    "src/robot_navigation/mdp/actions.py",
    "src/robot_navigation/mdp/rewards.py",
    "src/robot_navigation/mdp/randomization.py",
    "src/robot_navigation/agents/ppo_config.py",
    "src/robot_navigation/evaluation/evaluator.py",
    "src/robot_navigation/visualization/trajectories.py",
    "src/robot_navigation/benchmark_api.py",
    "scripts/train.py",
    "scripts/evaluate.py",
    "scripts/play.py",
    "scripts/record_video.py",
]


def _criterion(
    criterion_id: str,
    passed: bool,
    max_points: int,
    failure: str,
    measurements: dict[str, Any] | None = None,
    *,
    status: str | None = None,
) -> dict[str, Any]:
    resolved = status or ("pass" if passed else "fail")
    return {
        "id": criterion_id,
        "max_points": max_points,
        "awarded_points": max_points if resolved == "pass" else 0,
        "status": resolved,
        "failure": None if resolved == "pass" else failure,
        "measurements": measurements or {},
    }


def _load_configs(root: Path) -> tuple[dict[str, Any], list[str]]:
    sections = {
        "robot.yaml": "robot",
        "environment.yaml": "environment",
        "observations.yaml": "observations",
        "rewards.yaml": "rewards",
        "ppo.yaml": "ppo",
        "evaluation.yaml": "evaluation",
    }
    configs: dict[str, Any] = {}
    errors: list[str] = []
    for filename, section in sections.items():
        try:
            value = yaml.safe_load((root / "configs" / filename).read_text())
            if not isinstance(value, dict) or not isinstance(value.get(section), dict):
                errors.append(filename)
            else:
                configs[section] = value[section]
        except (OSError, yaml.YAMLError):
            errors.append(filename)
    return configs, errors


def _configurations_valid(configs: dict[str, Any], errors: list[str]) -> bool:
    if errors:
        return False
    try:
        environment = configs["environment"]
        observations = configs["observations"]
        training = configs["ppo"]
        evaluation = configs["evaluation"]
        return (
            int(environment["num_envs"]) > 0
            and int(environment["held_out_episodes"]) >= 100
            and int(observations["lidar_rays"]) == 64
            and float(observations["lidar_max_range_m"]) > 0
            and int(training["total_timesteps"]) > 0
            and int(evaluation["episodes"]) >= 100
            and int(evaluation["max_steps"]) > 0
            and int(evaluation["seed_start"]) >= int(environment["held_out_seed_start"])
            and float(evaluation["success_threshold"]) >= 0.8
            and float(evaluation["max_collision_rate"]) <= 0.1
        )
    except (KeyError, TypeError, ValueError):
        return False


def _evaluation_artifacts(
    root: Path,
    configs: dict[str, Any],
    independent_episodes: list[dict[str, Any]] | None,
    expected_gpu_uuid: str | None,
) -> tuple[bool, dict[str, Any]]:
    try:
        manifest = json.loads((root / "reports/run_manifest.json").read_text())
        report = json.loads((root / "reports/metrics.json").read_text())
    except (OSError, json.JSONDecodeError):
        return False, {"reason": "run manifest or metrics JSON is missing or malformed"}
    if not isinstance(manifest, dict) or not isinstance(report, dict):
        return False, {"reason": "run manifest and metrics must be JSON objects"}
    episodes = report.get("episodes")
    if not isinstance(episodes, list) or len(episodes) < 100:
        return False, {"episode_count": len(episodes) if isinstance(episodes, list) else 0}
    seeds = [row.get("seed") for row in episodes if isinstance(row, dict)]
    outcomes = [row.get("outcome") for row in episodes if isinstance(row, dict)]
    if len(seeds) != len(episodes) or any(not isinstance(seed, (str, int)) for seed in seeds):
        return False, {"reason": "episode records must have scalar seeds"}
    if len(set(seeds)) != len(seeds):
        return False, {"reason": "episode records must have unique seeds"}
    if any(value not in {"success", "collision", "timeout"} for value in outcomes):
        return False, {"reason": "episode records have unsupported outcome labels"}
    checkpoint = manifest.get("checkpoint_path")
    expected_hash = manifest.get("checkpoint_sha256")
    checkpoint_ok = False
    if isinstance(checkpoint, str) and isinstance(expected_hash, str):
        try:
            checkpoint_path = safe_path(root, checkpoint)
            checkpoint_ok = (
                checkpoint_path.is_file()
                and not checkpoint_path.is_symlink()
                and hash_file(checkpoint_path) == expected_hash
            )
        except (ValueError, OSError):
            checkpoint_ok = False
    training_seeds = manifest.get("training_seeds")
    seed_sets_disjoint = (
        isinstance(training_seeds, list)
        and all(isinstance(value, (str, int)) for value in training_seeds)
        and not {str(value) for value in training_seeds}.intersection(
            {str(value) for value in seeds}
        )
    )
    training_steps = manifest.get("training_timesteps")
    training_steps_valid = (
        isinstance(training_steps, int)
        and not isinstance(training_steps, bool)
        and training_steps >= int(configs.get("ppo", {}).get("total_timesteps", 1))
    )
    config_names = (
        "robot.yaml",
        "environment.yaml",
        "observations.yaml",
        "rewards.yaml",
        "ppo.yaml",
        "evaluation.yaml",
    )
    actual_config_hashes = {
        name: hash_file(root / "configs" / name)
        for name in config_names
        if (root / "configs" / name).is_file()
    }
    submitted_config_hashes = manifest.get("configuration_hashes")
    config_hashes_valid = (
        isinstance(submitted_config_hashes, dict)
        and submitted_config_hashes == actual_config_hashes
        and len(actual_config_hashes) == len(config_names)
    )
    versions = manifest.get("software_versions")
    software_versions_valid = (
        isinstance(versions, dict)
        and versions.get("isaac_lab") == "3.0.0"
        and str(versions.get("isaac_sim", "")).startswith("6.2")
        and str(versions.get("python", "")).startswith("3.12.")
        and str(versions.get("pytorch", "")).startswith("2.11.")
    )
    source_revision_valid = isinstance(manifest.get("source_revision"), str) and bool(
        manifest["source_revision"].strip()
    )
    gpu_uuid_valid = (
        isinstance(manifest.get("gpu_uuid"), str) and manifest.get("gpu_uuid") == expected_gpu_uuid
    )
    aggregate = report.get("aggregate")
    try:
        aggregate_valid = isinstance(aggregate, dict) and (
            aggregate.get("episodes") == len(episodes)
            and aggregate.get("successes") == outcomes.count("success")
            and aggregate.get("collisions") == outcomes.count("collision")
            and aggregate.get("timeouts") == outcomes.count("timeout")
            and math.isclose(
                float(aggregate.get("success_rate", -1)),
                outcomes.count("success") / len(episodes),
                rel_tol=1e-6,
                abs_tol=1e-6,
            )
            and math.isclose(
                float(aggregate.get("collision_rate", -1)),
                outcomes.count("collision") / len(episodes),
                rel_tol=1e-6,
                abs_tol=1e-6,
            )
            and math.isclose(
                float(aggregate.get("timeout_rate", -1)),
                outcomes.count("timeout") / len(episodes),
                rel_tol=1e-6,
                abs_tol=1e-6,
            )
        )
    except (TypeError, ValueError):
        aggregate_valid = False
    report_matches_independent = False
    if independent_episodes is not None and len(independent_episodes) == len(episodes):
        claimed = {str(row.get("seed")): row for row in episodes if isinstance(row, dict)}
        actual = {str(row["seed"]): row for row in independent_episodes}
        report_matches_independent = set(claimed) == set(actual)
        if report_matches_independent:
            for seed, actual_row in actual.items():
                claim = claimed[seed]
                if claim.get("outcome") != actual_row.get("outcome"):
                    report_matches_independent = False
                    break
                for field in ("return", "path_length_m", "shortest_path_m"):
                    try:
                        expected = float(actual_row[field])
                        observed = float(claim[field])
                    except (KeyError, TypeError, ValueError):
                        report_matches_independent = False
                        break
                    if not math.isclose(expected, observed, rel_tol=1e-2, abs_tol=0.02):
                        report_matches_independent = False
                        break
    details = {
        "episode_count": len(episodes),
        "unique_seed_count": len(set(seeds)),
        "training_eval_seeds_disjoint": seed_sets_disjoint,
        "training_timesteps_recorded": training_steps_valid,
        "configuration_hashes_match": config_hashes_valid,
        "software_versions_recorded": software_versions_valid,
        "source_revision_recorded": source_revision_valid,
        "gpu_uuid_matches": gpu_uuid_valid,
        "checkpoint_hash_matches": checkpoint_ok,
        "aggregate_counts_match": aggregate_valid,
        "report_matches_independent_run": report_matches_independent,
    }
    manifest_ok = all(
        (
            seed_sets_disjoint,
            training_steps_valid,
            config_hashes_valid,
            software_versions_valid,
            source_revision_valid,
            gpu_uuid_valid,
            checkpoint_ok,
            aggregate_valid,
        )
    )
    return manifest_ok, details


def _available_gpu_mib(gpu_uuid: str) -> int | None:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=uuid,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in result.stdout.splitlines():
        fields = [field.strip() for field in line.split(",", 1)]
        if len(fields) == 2 and fields[0] == gpu_uuid:
            try:
                return int(fields[1])
            except ValueError:
                return None
    return None


def evaluate(task: Any, snapshot: Path, directory: Path) -> dict[str, Any]:
    """Run portable checks and the candidate environment on Isaac/GPU."""
    geometry_result = run_python_worker(
        snapshot,
        task.evaluator_image or "python:3.12-slim",
        GEOMETRY_WORKER,
        {"cases": GEOMETRY_CASES},
        resource_record=directory / ".evaluation-resources.json",
    )
    observed = geometry_result.get("values", [])
    values = (
        {
            row["name"]: row["value"]
            for row in observed
            if isinstance(row, dict) and isinstance(row.get("name"), str) and "value" in row
        }
        if isinstance(observed, list)
        else {}
    )
    wrap = values.get("wrap")
    drive = values.get("drive")
    goal = values.get("goal")
    episode_metrics = values.get("episodes")
    drive_ok = (
        isinstance(drive, (list, tuple))
        and len(drive) == 2
        and all(
            isinstance(value, (int, float)) and abs(value - expected) < 1e-9
            for value, expected in zip(drive, (5.6, 10.4), strict=True)
        )
    )
    goal_ok = (
        isinstance(goal, (list, tuple))
        and len(goal) == 2
        and all(isinstance(value, (int, float)) for value in goal)
        and abs(goal[0] - math.hypot(3.0, 5.0)) < 1e-9
        and abs(goal[1] - math.atan2(5, 3) + math.pi / 3) < 1e-9
    )
    episodes_ok = isinstance(episode_metrics, dict) and (
        episode_metrics.get("episodes") == 3
        and episode_metrics.get("success_rate") == 1 / 3
        and episode_metrics.get("mean_return") == 8 / 3
    )
    geometry_ok = (
        isinstance(wrap, (int, float))
        and abs(wrap + math.pi) < 1e-9
        and drive_ok
        and goal_ok
        and values.get("lidar") == [0, 0.25, 1, 1]
        and episodes_ok
    )
    missing_files = [name for name in REQUIRED_FILES if not (snapshot / name).is_file()]
    config, config_errors = _load_configs(snapshot)
    configuration_ok = _configurations_valid(config, config_errors)
    tests = list((snapshot / "tests").glob("test_*.py")) if (snapshot / "tests").is_dir() else []
    readme = (
        (snapshot / "README.md").read_text(errors="replace").lower()
        if (snapshot / "README.md").is_file()
        else ""
    )
    docs_ok = all(word in readme for word in ("checkpoint", "resume", "held-out", "isaac", "gpu"))

    manifest_path = snapshot / "reports/run_manifest.json"
    checkpoint = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text())
            candidate_path = manifest.get("checkpoint_path") if isinstance(manifest, dict) else None
            candidate_hash = (
                manifest.get("checkpoint_sha256") if isinstance(manifest, dict) else None
            )
            if isinstance(candidate_path, str) and isinstance(candidate_hash, str):
                checked_path = safe_path(snapshot, candidate_path)
                if (
                    checked_path.is_file()
                    and not checked_path.is_symlink()
                    and hash_file(checked_path) == candidate_hash
                ):
                    checkpoint = candidate_path
        except (OSError, json.JSONDecodeError):
            checkpoint = None
        except ValueError:
            checkpoint = None

    gpu_free = _available_gpu_mib(task.gpu_devices[0]) if task.gpu_devices else None
    consent_available = all(os.environ.get(name) == "Y" for name in task.container_environment)
    simulation_result: dict[str, Any] | None = None
    if gpu_free is not None and gpu_free >= 4096 and configuration_ok and consent_available:
        eval_cfg = config["evaluation"]
        request = {
            "smoke_seed": 314159,
            "checkpoint_path": checkpoint,
            "seed_start": int(eval_cfg["seed_start"]),
            "episodes": int(eval_cfg["episodes"]),
            "max_steps": int(eval_cfg["max_steps"]),
        }
        try:
            simulation_result = run_python_worker(
                snapshot,
                task.docker_image,
                SIMULATOR_WORKER,
                request,
                timeout_seconds=min(int(task.timeout_seconds), 21600),
                resource_record=directory / ".evaluation-resources.json",
                gpu_devices=task.gpu_devices,
                memory_limit=task.memory_limit,
                cpu_cores=task.cpu_cores,
                scratch_limit_bytes=task.scratch_limit_bytes,
                scratch_executable=task.scratch_executable,
                shared_memory_bytes=task.shared_memory_bytes,
                network_policy=task.network_policy,
                container_environment={
                    name: os.environ[name]
                    for name in task.container_environment
                    if name in os.environ
                },
            )
        except (RuntimeError, TimeoutError, OSError) as exc:
            error = f"{type(exc).__name__}: {exc}"
            simulation_result = {
                "simulator_smoke": {"passed": False, "error": error},
                "policy": {"passed": False, "error": error},
            }
    episodes = None
    if isinstance(simulation_result, dict):
        policy = simulation_result.get("policy")
        candidate = policy.get("episodes") if isinstance(policy, dict) else None
        if (
            isinstance(policy, dict)
            and policy.get("passed") is True
            and isinstance(candidate, list)
            and all(isinstance(row, dict) for row in candidate)
        ):
            episodes = candidate
    manifest_ok, report_details = _evaluation_artifacts(
        snapshot,
        config,
        episodes,
        task.gpu_devices[0] if task.gpu_devices else None,
    )
    sim_smoke = (
        simulation_result.get("simulator_smoke") if isinstance(simulation_result, dict) else None
    )
    policy_result = simulation_result.get("policy") if isinstance(simulation_result, dict) else None

    if not consent_available:
        sim_status = "blocked"
        resource_error = (
            "NVIDIA license/privacy acceptance variables are missing from the evaluation process"
        )
        policy_status = "blocked"
        policy_failure = resource_error
    elif gpu_free is None or gpu_free < 4096:
        sim_status = "blocked"
        resource_error = f"selected GPU needs at least 4096 MiB free for simulator evaluation; available: {gpu_free if gpu_free is not None else 'unknown'} MiB"
        policy_status = "blocked"
        policy_failure = resource_error
    else:
        sim_passed = isinstance(sim_smoke, dict) and sim_smoke.get("passed") is True
        sim_status = "pass" if sim_passed else "fail"
        resource_error = (
            "Isaac environment creation, deterministic reset, or vectorized simulator step failed"
        )
        policy_metrics = policy_result.get("aggregate") if isinstance(policy_result, dict) else None
        success_rate = (
            policy_metrics.get("success_rate") if isinstance(policy_metrics, dict) else None
        )
        collision_rate = (
            policy_metrics.get("collision_rate") if isinstance(policy_metrics, dict) else None
        )
        try:
            policy_passed = (
                isinstance(policy_result, dict)
                and policy_result.get("passed") is True
                and isinstance(policy_metrics, dict)
                and policy_metrics.get("episodes") == int(config["evaluation"]["episodes"])
                and isinstance(success_rate, (int, float))
                and isinstance(collision_rate, (int, float))
                and success_rate >= float(config["evaluation"]["success_threshold"])
                and collision_rate <= float(config["evaluation"]["max_collision_rate"])
                and report_details.get("report_matches_independent_run") is True
            )
        except (KeyError, TypeError, ValueError):
            policy_passed = False
        policy_status = "pass" if policy_passed else "fail"
        policy_failure = (
            "checkpoint reload, independent held-out performance, or report parity failed"
        )

    record_passed = (
        episodes is not None and report_details.get("report_matches_independent_run") is True
    )
    record_status = "pass" if record_passed else "blocked" if sim_status == "blocked" else "fail"
    criteria = [
        _criterion(
            "geometry_contract",
            geometry_ok,
            20,
            "hidden kinematics, frame, LiDAR, or metric cases failed",
            values,
        ),
        _criterion(
            "project_structure",
            not missing_files,
            12,
            "required simulator, policy, benchmark API, script, or visualization modules are missing",
            {"missing": missing_files},
        ),
        _criterion(
            "configuration_contract",
            configuration_ok,
            10,
            "configuration files are invalid or conflict with the documented 64-beam, 100-episode, or performance thresholds",
            {"errors": config_errors},
        ),
        _criterion(
            "public_tests",
            len(tests) >= 5,
            8,
            "at least five focused project test modules are required",
            {"test_modules": len(tests)},
        ),
        _criterion(
            "reproducibility_manifest",
            manifest_ok,
            10,
            "run evidence is missing, inconsistent, seed-overlapping, or not tied to a sufficiently trained checkpoint",
            report_details,
        ),
        _criterion(
            "evaluation_record",
            record_passed,
            10,
            "per-episode report must match the independently executed held-out policy run",
            report_details,
            status=record_status,
        ),
        _criterion(
            "deliverable_documentation",
            docs_ok,
            5,
            "README must cover checkpoints, resume, held-out evaluation, Isaac Sim, and GPU prerequisites",
        ),
        _criterion(
            "simulator_smoke",
            sim_status == "pass",
            10,
            resource_error,
            {"gpu_free_mib": gpu_free, "result": sim_smoke},
            status=sim_status,
        ),
        _criterion(
            "held_out_policy",
            policy_status == "pass",
            15,
            policy_failure,
            {
                "gpu_free_mib": gpu_free,
                "aggregate": policy_result.get("aggregate")
                if isinstance(policy_result, dict)
                else None,
                "error": policy_result.get("error") if isinstance(policy_result, dict) else None,
            },
            status=policy_status,
        ),
    ]
    criteria.append(environment_criterion(task, snapshot, directory))
    return {
        "criteria": criteria,
        "verification": "dependency-isolated geometry cases and GPU-backed Isaac simulator/policy execution when the selected device has sufficient free memory",
    }
