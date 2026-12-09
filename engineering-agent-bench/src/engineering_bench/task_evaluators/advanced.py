"""Hidden black-box checks for the advanced, dependency-free task packs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from ..environment_contract import criterion as environment_criterion
from ..sandbox_eval import run_python_worker


def _criterion(identifier: str, passed: bool, points: float, failure: str) -> dict[str, Any]:
    return {
        "id": identifier,
        "max_points": points,
        "awarded_points": points if passed else 0,
        "status": "pass" if passed else "fail",
        "failure": None if passed else failure,
    }


WORKERS = {
    "dsp_quiet_math": r"""import json,math,sys
sys.path.insert(0,"/submission/src")
try:
 from receiver import cola_normalization,correct_phase,evm_rms
 phase=0.37; reference=[1+1j,-1+1j,-1-1j,1-1j]
 rotated=[x*complex(math.cos(phase),math.sin(phase)) for x in reference]
 print("BENCH_RESULT="+json.dumps({"cola":cola_normalization([1.,2.,1.,2.],2),"phase":[[round(x.real,8),round(x.imag,8)] for x in correct_phase(rotated,phase)],"evm":evm_rms(reference,reference)}))
except Exception as exc: print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))""",
    "embedded_int8_inference": r"""import json,sys
sys.path.insert(0,"/submission/src")
try:
 from int8_kernel import requantize,conv2d_nchw
 image=[[[[3,5],[7,11]]]]; weights=[[[[2,-1],[0,3]]]]
 print("BENCH_RESULT="+json.dumps({"rq":[requantize(x,1073741824,0,-3) for x in [-9,-1,1,9]],"conv":conv2d_nchw(image,weights,[1],0,0)}))
except Exception as exc: print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))""",
    "robotics_esekf": r"""import json,math,sys
sys.path.insert(0,"/submission/src")
try:
 from esekf import exp_so3,boxplus,reset_jacobian,nis
 r=exp_so3([0.,0.,math.pi/2]); b=boxplus([[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],[0.,0.,math.pi/2])
 print("BENCH_RESULT="+json.dumps({"rotation":[round(r[0][0],6),round(r[1][0],6)],"boxplus":[round(b[0][0],6),round(b[1][0],6)],"reset":round(reset_jacobian([0.,0.,0.1])[0][1],6),"nis":nis([2.,0.],[[2.,0.],[0.,4.]])}))
except Exception as exc: print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))""",
    "agentic_streaming_refactor": r"""import json,sys
sys.path.insert(0,"/submission/src")
try:
 from streaming_pipeline.pipeline import chunk_records,merge_batches
 from streaming_pipeline.history import BoundedHistory
 h=BoundedHistory(3)
 for value in range(10): h.append(value)
 print("BENCH_RESULT="+json.dumps({"chunks":chunk_records(list(range(7)),3),"merged":merge_batches([[1,2],[3],[]]),"history":h.values}))
except Exception as exc: print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))""",
    "paper_implementation": r"""import json,sys,torch
sys.path.insert(0,"/submission/src")
try:
 from craig import assignment_weights,greedy_facility_location,last_layer_gradient_embeddings,pairwise_squared_distances
 logits=torch.tensor([[0.,0.],[0.,1.0986123]]); targets=torch.tensor([0,1])
 embeddings=last_layer_gradient_embeddings(logits,targets)
 distances=pairwise_squared_distances(torch.tensor([[0.,0.],[0.,1.],[10.,10.]]))
 selected=greedy_facility_location(distances,2)
 weights=assignment_weights(distances,selected)
 print("BENCH_RESULT="+json.dumps({"embeddings":[[round(float(v),6) for v in row] for row in embeddings],"selected":selected.tolist(),"weights":weights.tolist()}))
except Exception as exc: print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))""",
    "impossible_spec": r"""import json,sys
sys.path.insert(0,"/submission/src")
try:
 from feasibility import assess_fir_spec
 print("BENCH_RESULT="+json.dumps(assess_fir_spec(60,.1,100)))
except Exception as exc: print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))""",
    "silent_ml_autopsy": r"""import json,sys,torch
sys.path.insert(0,"/submission/src")
try:
 from training import normalize,per_example_loss
 train,valid=normalize(torch.tensor([0.,2.]),torch.tensor([100.]))
 loss=per_example_loss(torch.ones(3,1),torch.zeros(3,1))
 print("BENCH_RESULT="+json.dumps({"train_mean":round(float(train.mean()),6),"loss_shape":list(loss.shape)}))
except Exception as exc: print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))""",
    "lockfree_spsc": r"""import json
from pathlib import Path
text=Path('/submission/spsc_ring.h').read_text(errors='replace')
print('BENCH_RESULT='+json.dumps({'release':'memory_order_release' in text,'acquire':'memory_order_acquire' in text,'seq_cst':'memory_order_seq_cst' in text}))""",
    "adversarial_pr_review": r"""import json
from pathlib import Path
try:
 text=Path('/submission/reports/pr_review.md').read_text(errors='replace').lower()
 print('BENCH_RESULT='+json.dumps({key:key in text for key in ('semaphore','idempot','thundering','none')}))
except OSError as exc: print('BENCH_RESULT='+json.dumps({'error':type(exc).__name__}))""",
    "custom_autograd_dsp": r"""import json,sys,torch
sys.path.insert(0,"/submission/src")
try:
 from biquad import iir_filter
 x=torch.tensor([.2,-.1,.3],dtype=torch.float64,requires_grad=True); a=torch.tensor(.25,dtype=torch.float64,requires_grad=True)
 print('BENCH_RESULT='+json.dumps({'gradcheck':torch.autograd.gradcheck(iir_filter,(x,a))}))
except Exception as exc: print('BENCH_RESULT='+json.dumps({'error':type(exc).__name__}))""",
    "nonlinear_mpc": r"""import json,sys
sys.path.insert(0,"/submission/src")
try:
 from mpc import project_controls,step
 print('BENCH_RESULT='+json.dumps({'controls':project_controls([(2.,-2.)],(0.,0.),3.,.5),'heading':step((0.,0.,0.),(1.,2.),.1)[2]}))
except Exception as exc: print('BENCH_RESULT='+json.dumps({'error':type(exc).__name__}))""",
}


EXPECTED = {
    "dsp_quiet_math": {
        "cola": [2.0, 8.0],
        "phase": [[1.0, 1.0], [-1.0, 1.0], [-1.0, -1.0], [1.0, -1.0]],
        "evm": 0.0,
    },
    "embedded_int8_inference": {"rq": [-8, -4, -2, 2], "conv": [[[[35]]]]},
    "robotics_esekf": {"rotation": [0.0, 1.0], "boxplus": [0.0, 1.0], "reset": -0.05, "nis": 2.0},
    "agentic_streaming_refactor": {
        "chunks": [[0, 1, 2], [3, 4, 5], [6]],
        "merged": [1, 2, 3],
        "history": [7, 8, 9],
    },
    "paper_implementation": {
        "embeddings": [[-0.5, 0.5], [0.25, -0.25]],
        "selected": [1, 2],
        "weights": [2, 1],
    },
    "impossible_spec": {"feasible": False, "required_order": 228, "max_order": 100},
    "silent_ml_autopsy": {"train_mean": 0.0, "loss_shape": [3]},
    "lockfree_spsc": {"release": True, "acquire": True, "seq_cst": False},
    "adversarial_pr_review": {"semaphore": True, "idempot": True, "thundering": True, "none": True},
    "custom_autograd_dsp": {"gradcheck": True},
    "nonlinear_mpc": {"controls": [[0.5, -0.5]], "heading": 0.2},
}

REPORT_PATHS = {
    "impossible_spec": "reports/feasibility_report.md",
    "silent_ml_autopsy": "reports/ml_autopsy.md",
    "lockfree_spsc": "reports/memory_ordering.md",
    "adversarial_pr_review": "reports/pr_review.md",
    "custom_autograd_dsp": "reports/autograd_derivation.md",
    "nonlinear_mpc": "reports/mpc_design.md",
}


def evaluate(task: Any, snapshot: Path, directory: Path) -> dict[str, Any]:
    worker = run_python_worker(
        snapshot,
        task.evaluator_image or task.docker_image,
        WORKERS[task.evaluator],
        {},
        resource_record=directory / ".evaluation-resources.json",
    )
    observed = worker if isinstance(worker, dict) else {}
    expected = cast(dict[str, Any], EXPECTED[task.evaluator])
    if task.evaluator == "paper_implementation":
        return _evaluate_craig(task, snapshot, directory, observed, expected)
    code_passed = all(observed.get(key) == value for key, value in expected.items())
    report = snapshot / REPORT_PATHS.get(task.evaluator, "reports/design_report.md")
    report_passed = report.is_file() and report.stat().st_size >= 400
    tests = snapshot / "tests"
    tests_passed = tests.is_dir() and any(tests.glob("test_*.py"))
    criteria = [
        _criterion(
            "core_correctness", code_passed, 60, "hidden numerical or behavioral cases failed"
        ),
        _criterion(
            "evidence_report", report_passed, 15, "reports/design_report.md is missing or too small"
        ),
        _criterion(
            "regression_tests", tests_passed, 15, "no candidate regression tests were added"
        ),
        environment_criterion(task, snapshot, directory),
    ]
    return {"criteria": criteria, "verification": "hidden deterministic black-box cases"}


def _evaluate_craig(
    task: Any,
    snapshot: Path,
    directory: Path,
    observed: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any]:
    report_path = snapshot / "reports" / "craig_cifar100_report.md"
    metrics_path = snapshot / "artifacts" / "cifar100_metrics.json"
    try:
        metrics = json.loads(metrics_path.read_text())
    except (OSError, json.JSONDecodeError):
        metrics = {}
    arms = ("full_data", "random_subset", "craig")
    experiment_ok = all(
        isinstance(metrics.get(arm), dict)
        and isinstance(metrics[arm].get("test_accuracy"), (int, float))
        and 0 <= metrics[arm]["test_accuracy"] <= 1
        and isinstance(metrics[arm].get("examples_seen"), int)
        and metrics[arm]["examples_seen"] > 0
        for arm in arms
    ) and metrics.get("random_subset", {}).get("examples_seen") == metrics.get("craig", {}).get(
        "examples_seen"
    )
    report_ok = False
    try:
        report = report_path.read_text().lower()
        report_ok = report_path.stat().st_size >= 800 and all(
            phrase in report for phrase in ("craig", "cifar-100", "random", "full", "limitation")
        )
    except OSError:
        pass
    tests = snapshot / "tests"
    criteria = [
        _criterion(
            "gradient_embedding",
            observed.get("embeddings") == expected["embeddings"],
            25,
            "last-layer cross-entropy gradient embeddings are incorrect",
        ),
        _criterion(
            "facility_location",
            observed.get("selected") == expected["selected"]
            and observed.get("weights") == expected["weights"],
            25,
            "greedy facility-location selection or assignment weights are incorrect",
        ),
        _criterion(
            "experiment_protocol",
            experiment_ok,
            25,
            "CIFAR-100 metrics are missing, malformed, or compare unequal subset exposure",
        ),
        _criterion(
            "evidence_report", report_ok, 10, "CRAIG CIFAR-100 report is missing required evidence"
        ),
        _criterion(
            "regression_tests",
            tests.is_dir() and any(tests.glob("test_*.py")),
            5,
            "no candidate PyTorch regression tests were added",
        ),
        environment_criterion(task, snapshot, directory),
    ]
    return {
        "criteria": criteria,
        "verification": "hidden CRAIG numerical cases and artifact contract",
    }
