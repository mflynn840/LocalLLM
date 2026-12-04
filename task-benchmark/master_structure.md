engineering-agent-bench/
├── README.md
├── pyproject.toml
├── uv.lock
├── benchmark.yaml
│
├── tasks/
│   ├── 01_robotics_isaac/
│   ├── 02_parametric_cad/
│   ├── 03_yolo26_hailo/
│   ├── 04_multifile_debugging/
│   └── 05_factory_game/
│
├── harness/
│   ├── agent_runner.py
│   ├── environment_manager.py
│   ├── resource_monitor.py
│   ├── token_tracker.py
│   ├── execution_logger.py
│   ├── artifact_collector.py
│   ├── evaluator.py
│   └── report_generator.py
│
├── adapters/
│   ├── openai_compatible.py
│   ├── llama_cpp.py
│   ├── ollama.py
│   └── vllm.py
│
├── environments/
│   ├── robotics/
│   ├── cad/
│   ├── ml_training/
│   ├── hailo_compilation/
│   ├── debugging/
│   └── frontend/
│
├── configs/
│   ├── models/
│   ├── execution_profiles/
│   └── hardware/
│
├── private_evaluation/
│   ├── rubrics/
│   ├── hidden_tests/
│   ├── reference_solutions/
│   └── test_fixtures/
│
├── scripts/
│   ├── setup_environments.sh
│   ├── download_assets.sh
│   ├── run_benchmark.py
│   ├── evaluate_run.py
│   └── compare_models.py
│
├── runs/
│   └── <model>/<task>/<run_id>/
│       ├── workspace/
│       ├── artifacts/
│       ├── execution.jsonl
│       ├── resources.csv
│       ├── token_usage.json
│       └── evaluation.json
│
└── reports/
    ├── leaderboard.csv
    ├── model_comparisons/
    └── visualizations/


    ![alt text](diagram.png)