# MASTER OFFLINE AI, KNOWLEDGE AND HOMELAB ARCHIVE

**Status convention**

- `[x]` Completed
- `[ ]` Outstanding or unverified
- IP: In progress
- SKIP: Intentionally skipped
- TODO: Requires further investigation

# PART I: ARTIFICIAL INTELLIGENCE MODELS

---

## 1. LARGE LANGUAGE MODELS

### Tencent HY4
- [ ] Q4_K_M
- [ ] Q8_0

### Inkling 2 Small
- [ ] Q4_K_M (~344 GiB; 10 split GGUF files; previously checked, but no matching checkpoint found on Modalix)
- [ ] Q6_K
- [ ] Q8_0 (~623 GB in MXFP8; exceeds Modalix free space)
- [ ] Heretic

### Ripple-65B Preview
- [x] Q8_0 GGUF (~68.8 GB; both weight shards verified on Modalix)
- https://huggingface.co/ricursiveAI/Ripple-65B-Preview
- Quantized files: https://huggingface.co/Chungulus/Ripple-65B-Preview-Q8_0-GGUF

### Google Gemma 4
- [ ] 31B-it Q8_0 GGUF (IP: downloading to Modalix; includes BF16 vision projector and Q8 MTP; ~34.4 GB)
- [ ] 26B-A4B-it Q8_0 GGUF (not selected)
- [ ] 12B-it Q8_0 GGUF (not selected)
- [ ] E4B-it Q8_0 GGUF (not selected)
- [ ] E2B-it Q8_0 GGUF (not selected)
- https://huggingface.co/unsloth/gemma-4-31B-it-GGUF

### Reflection Beam 1.0 501B-A23B
- [ ] FP8 (Q8-class) checkpoint (~503.3 GB; exceeds Modalix free space)
- https://huggingface.co/reflection/Beam-1.0-501B-A23B-FP8

### Meta Muse Spark Open 816B-A42B
- [ ] Q8/FP8 checkpoint (not downloaded; at least ~816 GB of weights at 8-bit, exceeds Modalix capacity)
- https://huggingface.co/meta-models/Muse-Spark-Open-816B-A42B

### Ling 3.2 Flash
- [ ] Q4_K_M
- [ ] Q6_K
- [ ] Q8_0
- [ ] Heretic

### Qwen 4
- [x] Q4_K_M
- [ ] Q6_K
- [ ] Q8_0
- [ ] Heretic Q4
- [x] Heretic Qq (exact quantization label needs confirmation)
- [x] Heretic Q8

### Qwen Flash Next
- [x] Q4_K_M
- [x] Q6_K
- [x] Q8_0
- [ ] Heretic Q4
- [ ] Heretic Q6
- [x] Heretic Q8

### Amazon Ergo
- [x] MXFP4 (Vultr GGUF; all 5 shards verified on Modalix)
- [ ] Heretic

### Kimi 3.1
- [ ] Q4_K_M
- [ ] Heretic

### GLM 5.3
- [ ] Q4_K_M
- [ ] Q6_K
- [ ] Q8_0
- [ ] Heretic

### GLM 5.3 Flash
- [x] Q4_K_M (Elaina)
- [ ] Q6_K
- [ ] Q8_0
- [ ] Heretic

### DeepSeek V4.1
- [ ] Q4_K_M
- [ ] Q6_K
- [ ] Q8_0
- [ ] Heretic variant, if available
- [ ] Speculative decoding components

### DeepSeek V4.1 Flash
- [ ] Q4_K_M
- [ ] Q6_K (SKIP: Not significantly smaller than Q8)
- [ ] Q8_0 (IP)
- [ ] Heretic

### MiniMax 2.7
- [ ] Q4_K_M
- [ ] Q8_0

### GPT-OSS 120B Heretic
- [x] MXFP4_MOE (both GGUF shards verified on Modalix)

### Xiaomi MiMo-V2.6 Pro MOPD
- [ ] Model checkpoint
- Frontier reasoning, coding and multimodal intelligence.
- https://huggingface.co/XiaomiMiMo/MiMo-V2.6-Pro-MOPD

### Step-5 Preview
- [ ] Model checkpoint
- Agentic coding, professional tasks and reasoning.
- https://huggingface.co/SHSLab/Step-5-Preview-BF16

### Mistral Medium 3.5 128B
- [ ] Model checkpoint
- Dense-model reasoning and multilingual coding.
- https://huggingface.co/mistralai/Mistral-Medium-3.5-128B

### NVIDIA Nemotron 3.5 Bolt 74B-A9B
- [ ] Model checkpoint
- Efficient multimodal and agentic inference.
- https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-BF16
- Modalix storage check found no Nemotron-named checkpoint.

### IFM K2-Horizon 32B
- [ ] Model checkpoint
- Dense reasoning, mathematics and scientific coding.

### LLM supporting files
- [ ] Tokenizers
- [ ] Model configurations
- [ ] Chat templates
- [ ] Multimodal projectors
- [ ] Speculative decoding weights
- [ ] Model documentation
- [ ] Original checkpoints where practical
- [ ] Licenses

---

## 2. MATHEMATICAL REASONING AND FORMAL THEOREM PROVING

Specialized models capable of generating mathematical proofs that can be checked by formal proof assistants instead of relying entirely on LLM judgment.

- [ ] Goedel-Prover-V2-32B
  - Formal theorem proving and self-correction.
  - https://huggingface.co/Goedel-LM/Goedel-Prover-V2-32B
- [ ] Goedel-Prover-V2-8B
  - Smaller, efficient formal reasoning. Download queued for Modalix (~16.4 GB, BF16 checkpoint).
  - https://huggingface.co/Goedel-LM/Goedel-Prover-V2-8B
- [ ] Kimina-Prover
  - Formal reasoning with test-time search.
  - https://huggingface.co/AI-MO
- [ ] DeepSeek-Prover-V2
  - Mathematical proof generation.
  - https://huggingface.co/deepseek-ai

---

## 3. WORLD MODELS, ROBOTICS AND AUTONOMOUS VEHICLES

### World models

- [x] NVIDIA Cosmos 3
  - [x] Edge checkpoint (`Cosmos3/Edge`; complete on Modalix)
- [x] NVIDIA Isaac GR00T
  - [x] N1.7 original checkpoint
  - [x] Cosmos-Reason2-2B VLM backbone
- [x] PAN 2 (~81 GiB; `Models/PAN2`)
  - [x] Original checkpoint: 14 transformer safetensors shards, 4 text-encoder safetensors shards, and one VAE checkpoint
  - [x] Supporting files: tokenizer, model configs, scheduler and safety-checker configs, indexes, license, and readme
- [ ] Thinker WM
  - [ ] Original checkpoint

### Advanced robotics foundation models

- [ ] NVIDIA Alpamayo 2 Super
  - 34B autonomous vehicle foundation model.
  - https://huggingface.co/nvidia/Alpamayo2-Super
- [ ] Physical Intelligence π₀.₅
  - General-purpose robot manipulation. Download queued for Modalix (~14.5 GB, original checkpoint).
  - https://huggingface.co/lerobot/pi05_base
- [ ] Physical Intelligence π₀
  - General-purpose vision-language-action policy.
  - https://huggingface.co/lerobot/pi0_base
- [ ] OpenPIE 0.6
  - Open reimplementation of π₀.₆.
  - https://huggingface.co/exla-ai/openpie-0.6
- [ ] GroundingPI
  - Spatial reasoning and physical-world visual grounding.

---

## 4. COMPUTER VISION AND SPATIAL INTELLIGENCE

### Core computer vision

- [x] Depth Anything 3
- [x] Segment Anything Model
- [x] DINOv3
- [ ] Verify original checkpoints are preserved for all computer vision models (TODO)
- [ ] Verify original source code is preserved for all computer vision models (TODO)

### Spatial intelligence and 3D perception

These models infer geometric information about observed environments rather than simply generating plausible 3D assets.

- [ ] VGGT-Omega
  - Visual geometric foundation model.
  - https://huggingface.co/facebook/VGGT-Omega
- [ ] MapAnything
  - Multi-view 3D reconstruction, camera pose estimation and scene geometry.
  - https://huggingface.co/facebook/map-anything-apache
- [ ] SenseNova-Vision-7B-MoT
  - Unified segmentation, spatial understanding, detection, OCR, keypoints and geometric reconstruction.
  - https://huggingface.co/sensenova/SenseNova-Vision-7B-MoT

---

## 5. VIDEO AND IMAGE GENERATION

### LTX 2.5
- [ ] Full checkpoint
- [ ] Distilled checkpoint
- [ ] FP8, if available

### Wan 2.2
- [ ] T2V-A14B
- [ ] I2V-A14B
- [ ] TI2V-5B (download queued for Modalix; ~34.2 GB)
- [ ] FP8 variants
- https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B

### FLUX.2
- [ ] Dev
- [ ] Klein 4B
- [ ] Klein 9B
- [ ] FP8 variants

### Ming Image
- [ ] Highest-quality released checkpoint

### Additional image and video models

- [ ] Qwen-Image-2512
  - High-quality image generation.
  - https://huggingface.co/Qwen/Qwen-Image-2512
- [ ] Qwen-Image-Edit-2511
  - Instruction-based image editing.
  - https://huggingface.co/Qwen/Qwen-Image-Edit-2511
- [ ] ByteDance Lance
  - Unified image and video generation, editing and understanding.
  - https://huggingface.co/bytedance-research/Lance
- [ ] NVIDIA Qwen-Image Flash
  - Distilled image generation.

### Supporting files

- [ ] Text encoders
- [x] T5 Base text encoder (892 MB; ComfyUI models)
- [ ] Tokenizers
- [ ] VAEs
- [ ] Upscalers
- [ ] Model configurations
- [ ] ComfyUI workflows
- [ ] ComfyUI custom nodes

---

## 6. 3D GENERATION

### TRELLIS.2
- [x] 4B original checkpoint

### Hunyuan3D
- [x] 2.1 (7.37 GB; ComfyUI models)
- [x] 2mv FP16 (4.93 GB; ComfyUI models)

### SAM 3D Objects
- [ ] Original checkpoint

### SAM 3D Body
- [x] DINOv3 variant

---

## 7. VOICE AND AUDIO

### Whisper
- [x] Large-v3
- [ ] Small

### Stable Audio Open
- [x] 1.0 (4.85 GB; ComfyUI models)
- [ ] Small

### Kokoro
- [x] 82M

---

## 8. SCIENTIFIC MODELS AND PHYSICS SIMULATION

### AlphaFold 3
- [ ] Official model weights
- [ ] Inference source code
- [ ] Genetic sequence databases
- [ ] Protein structure databases
- [ ] Chemical component databases
- [ ] Docker container

### MKA
- [ ] Confirm exact model identity
- [ ] Original checkpoint

### Physics foundation models

- [ ] Walrus
  - General-purpose continuum physics simulation.
  - https://huggingface.co/polymathic-ai/walrus
- [x] Poseidon
  - [x] Poseidon-B (631 MB weights plus config; `Physics/Poseidon-B`)
  - Learning solutions to partial differential equations.
  - https://huggingface.co/models?search=Poseidon
- [ ] Platonic Reasoner Physics
  - Reasoning over physical simulation data.

---

## 9. TIME-SERIES FOUNDATION MODELS

Useful for signal processing, sensor measurements, predictive maintenance and anomaly detection.

- [x] Amazon Chronos-3 Large (3.02 GB weights plus config; `TimeSeries/Chronos-3-Large`)
  - 2B parameters.
  - https://huggingface.co/amazon/chronos-3-large
- [ ] Google TimesFM 3.0
  - 300M parameters.
  - https://huggingface.co/google/timesfm-3.0-pytorch
- [x] TiRex-2 (330 MB weights plus config files; `TimeSeries/TiRex-2`)
  - 82.5M parameters.
  - https://huggingface.co/NX-AI/TiRex-2
- [ ] Mistral Timestral

---

# PART II: KNOWLEDGE AND EDUCATIONAL ARCHIVES

## 10. EDUCATIONAL KNOWLEDGE

### OpenStax

- [ ] All relevant STEM textbooks
- [ ] PDF formats
- [ ] Machine-readable formats

### LibreTexts

- [ ] Mathematics
- [ ] Computer science
- [ ] Engineering
- [ ] Physics
- [ ] Chemistry
- [ ] Biology
- [ ] Statistics

### MIT OpenCourseWare

- [ ] Complete downloadable course packages
- [ ] Lecture notes
- [ ] Assignments
- [ ] Solutions where available
- [ ] Lecture videos where practical

### Priority educational subjects

- [ ] Computer science
- [ ] Software engineering
- [ ] Machine learning
- [ ] Deep learning
- [ ] Reinforcement learning
- [ ] Computer vision
- [ ] Robotics
- [ ] Sensor fusion
- [ ] Embedded systems
- [ ] Electrical engineering
- [ ] Mechanical engineering
- [ ] Linear algebra
- [ ] Calculus
- [ ] Differential equations
- [ ] Probability and statistics
- [ ] Numerical methods
- [ ] Optimization
- [ ] Physics
- [ ] Chemistry
- [ ] Biology

---

## 11. KNOWLEDGE AND RESEARCH DATASETS

### Wikipedia
- [ ] English full Kiwix archive with images
- [ ] English XML database dump

### arXiv
- [ ] Complete metadata
- [ ] PDF archive
- [ ] LaTeX source archive

### peS2o
- [ ] V2 complete dataset

### OpenScholar
- [ ] DataStore V2
- [ ] Precomputed embeddings
- [ ] Retrieval models
- [ ] Reranking models

### OpenAlex
- [ ] Complete database snapshot

### S2ORC
- [ ] Open-access full-text scientific papers

### PubMed
- [ ] Complete annual baseline
- [ ] Incremental updates

### PubMed Central
- [ ] Open-access full-text articles

### Stack Exchange archives

- [ ] Stack Overflow
- [ ] Mathematics
- [ ] MathOverflow
- [ ] Cross Validated
- [ ] Computer Science
- [ ] Artificial Intelligence
- [ ] Robotics
- [ ] Electrical Engineering
- [ ] Engineering
- [ ] Physics
- [ ] Chemistry
- [ ] Biology
- [ ] Unix and Linux
- [ ] Ask Ubuntu
- [ ] Super User
- [ ] Server Fault
- [ ] Software Engineering
- [ ] Data Science
- [ ] 3D Printing

---

# PART III: AI, SCIENTIFIC AND ENGINEERING SOFTWARE

## 12. AI INFERENCE AND TRAINING SOFTWARE

### LLM inference

- [ ] llama.cpp
  - [ ] Source code
  - [ ] CUDA builds
  - [ ] ROCm builds
  - [ ] Vulkan builds
- [ ] Strata
  - [ ] Source code
  - [ ] Compatible inference builds
- [ ] vLLM
- [ ] SGLang
- [ ] Ollama

### Deep learning frameworks

- [ ] PyTorch
  - [ ] CUDA versions
  - [ ] ROCm versions
  - [ ] CPU versions
- [ ] Hugging Face Transformers
- [ ] Hugging Face Diffusers
- [ ] Hugging Face Datasets
- [ ] Hugging Face Hub
- [ ] Hugging Face Accelerate
- [ ] Hugging Face Tokenizers
- [ ] Safetensors
- [ ] Lightning
- [ ] ComfyUI

### Fine-tuning and model modification

- [ ] Unsloth
- [ ] Heretic
- [ ] PEFT
- [ ] TRL
- [ ] LoRA

### Quantization and optimization

- [ ] BitsAndBytes
- [ ] TorchAO
- [ ] AutoRound
- [ ] GPTQModel

### Model deployment

- [ ] ONNX
- [ ] ONNX Runtime
- [ ] TensorRT
- [ ] TensorRT-LLM
- [ ] OpenVINO
- [ ] OpenCV
- [ ] Ultralytics

### Numerical and scientific computing

- [ ] NumPy
  - [ ] Current 2.x
  - [ ] Legacy 1.26.4
- [ ] SciPy
- [ ] Scikit-learn
- [ ] Pandas
- [ ] Polars
- [ ] Matplotlib

### MLOps and experimentation

- [ ] Ray
- [ ] Optuna
- [ ] Hydra
- [ ] MLflow
- [ ] DVC

---

## 13. ROBOTICS AND ENGINEERING SOFTWARE

### Robotics middleware

- [ ] ROS 2
  - [ ] Jazzy LTS
  - [ ] Humble LTS

### Robotics simulation

- [ ] NVIDIA Isaac Sim
- [ ] NVIDIA Isaac Lab
- [ ] NVIDIA Isaac ROS
- [ ] Gazebo
- [ ] MuJoCo
- [ ] PyBullet

### Perception and point-cloud processing

- [ ] Open3D
- [ ] Point Cloud Library

### Sensor fusion and numerical optimization

- [ ] GTSAM
- [ ] Ceres Solver
- [ ] Eigen

### SLAM and navigation

- [ ] ORB-SLAM3
- [ ] RTAB-Map
- [ ] Nav2
- [ ] MoveIt 2

### Autonomous systems

- [ ] PX4
- [ ] ArduPilot

### CAD, electronics and manufacturing

- [ ] FreeCAD
- [ ] OpenSCAD
- [ ] Blender
- [ ] OrcaSlicer
- [ ] KiCad

---

## 14. RAG AND KNOWLEDGE RETRIEVAL

### Vector databases and retrieval infrastructure

- [ ] Qdrant
- [ ] FAISS
- [ ] Milvus
- [ ] ChromaDB
- [ ] PostgreSQL
- [ ] pgvector
- [ ] Apache Lucene
- [ ] Elasticsearch

### Retrieval frameworks

- [ ] Sentence Transformers
- [ ] LlamaIndex
- [ ] LangChain

### Document processing

- [ ] Docling
- [ ] PyMuPDF
- [ ] Apache Tika
- [ ] Tesseract OCR

### Supporting models and data

- [ ] Embedding model checkpoints
- [ ] Reranking model checkpoints
- [ ] Document processing pipelines
- [ ] Precomputed dataset embeddings
- [ ] Vector database backups
- [ ] Original source documents
- [ ] Document metadata

---

# PART IV: OPERATING SYSTEMS AND DEVELOPMENT ENVIRONMENTS

## 15. OPERATING SYSTEMS AND DRIVERS

### Operating systems

- [ ] Ubuntu
  - [ ] 24.04 LTS Desktop
  - [ ] 24.04 LTS Server
  - [ ] 22.04 LTS Desktop
  - [ ] 22.04 LTS Server
- [ ] Debian
  - [ ] Stable installation images
- [ ] Linux kernel
  - [ ] Compatible stable releases
  - [ ] Compatible LTS releases

### AMD GPU software

- [ ] AMD ROCm
  - [ ] R9700-compatible releases
  - [ ] Runtime libraries
  - [ ] Development libraries
- [ ] AMD GPU drivers

### NVIDIA GPU software

- [ ] NVIDIA CUDA
  - [ ] RTX 5080-compatible releases
  - [ ] Jetson-compatible releases
- [ ] NVIDIA GPU drivers
- [ ] cuDNN
- [ ] NVIDIA JetPack

### Embedded accelerator toolchains

- [ ] Hailo Dataflow Compiler
- [ ] HailoRT
- [ ] SiMa.ai development toolchain

### Container runtimes

- [ ] Docker
- [ ] Docker Compose
- [ ] Podman
- [ ] NVIDIA Container Toolkit

---

## 16. PROGRAMMING LANGUAGES AND BUILD TOOLS

### Python

- [ ] Python 3.10
- [ ] Python 3.11
- [ ] Python 3.12
- [ ] Python 3.13
- [ ] Compatible package wheels
- [ ] pip
- [ ] uv
- [ ] Conda
- [ ] Miniconda

### C and C++

- [ ] GCC
- [ ] Clang
- [ ] LLVM
- [ ] Standard libraries
- [ ] CMake
- [ ] Ninja
- [ ] Make
- [ ] GDB
- [ ] Valgrind

### Rust

- [ ] Rust compiler
- [ ] Cargo
- [ ] Offline crate dependencies

### Java

- [ ] OpenJDK LTS releases

### JavaScript and TypeScript

- [ ] Node.js LTS
- [ ] npm
- [ ] pnpm
- [ ] TypeScript

### Version control

- [ ] Git
- [ ] Git LFS

---

## 17. OFFLINE DOCUMENTATION

### Programming documentation

- [ ] Python documentation
- [ ] C++ reference documentation
- [ ] Rust documentation
- [ ] MDN Web Docs

### Operating system documentation

- [ ] Linux man pages
- [ ] Docker documentation

### AI and scientific computing documentation

- [ ] PyTorch documentation
- [ ] NumPy documentation
- [ ] SciPy documentation
- [ ] Scikit-learn documentation
- [ ] OpenCV documentation
- [ ] Hugging Face documentation

### Robotics and accelerator documentation

- [ ] ROS 2 documentation
- [ ] CUDA documentation
- [ ] ROCm documentation
- [ ] ONNX documentation
- [ ] TensorRT documentation

### Development and database documentation

- [ ] PostgreSQL documentation
- [ ] Git documentation
- [ ] CMake documentation

---

# PART V: HOMELAB AND PRIVATE RESEARCH CLOUD

## 18. CORE INFRASTRUCTURE STACK

| Function | Selected software |
|---|---|
| Operating system | Ubuntu Server 24.04 LTS |
| Virtualization | KVM + QEMU + libvirt |
| Containers | Docker Compose |
| Compute scheduling | Slurm |
| Git hosting | Forgejo |
| CI/CD | Forgejo Actions + Runner |
| Infrastructure automation | Ansible |
| Home automation | Home Assistant OS |
| Storage | OpenZFS |
| Backup | Restic |
| Monitoring | Prometheus + Grafana |
| Authentication | Authentik |
| Container registry | Harbor |
| Database | PostgreSQL |
| AI interface | Open WebUI |
| AI API gateway | LiteLLM |

These form the backbone of the system. Additional services should provide distinct capabilities rather than unnecessarily duplicate existing infrastructure.

---

## 19. VIRTUALIZATION AND SYSTEM MANAGEMENT

### Virtualization

- [ ] Ubuntu Server 24.04 LTS
  - Primary host operating system.
- [ ] KVM
  - Hardware virtualization.
- [ ] QEMU
  - Virtual machine execution.
- [ ] libvirt
  - Virtual machine lifecycle management.
- [ ] Cockpit
  - Browser-based Linux administration.
- [ ] Cockpit Machines
  - Browser-based virtual machine management.

### Container management

- [ ] Docker Engine
  - Application containers.
- [ ] Docker Compose
  - Multi-container application deployment.
- [ ] Dockge
  - Compose stack administration.

### Infrastructure automation

- [ ] Ansible
  - Automated server configuration.
- [ ] OpenTofu
  - Declarative infrastructure provisioning.
- [ ] cloud-init
  - Automated virtual machine initialization.
- [ ] Packer
  - Reproducible virtual machine images.

### Future container orchestration

- [ ] Kubernetes (archive only initially)
- [ ] Helm (archive only initially)

### Architecture decisions

- Use bare-metal Ubuntu rather than Proxmox as the primary AI server operating system.
- Maintain direct access to AMD and NVIDIA GPUs.
- Use KVM for isolated virtual machines.
- Use Docker Compose for application services.
- Use Slurm for compute resource scheduling.
- Preserve Kubernetes and Helm for future experimentation rather than introducing their complexity immediately.

---

## 20. SELF-HOSTED GIT AND CI/CD

### Source control and project management

- [ ] Forgejo
  - Git repositories, pull requests, issues, releases and collaboration.
  - https://forgejo.org/
- [ ] Forgejo Actions
  - GitHub Actions-style CI/CD workflows.
- [ ] Forgejo Actions Runner
  - Automated CI/CD pipeline execution.
- [ ] Git LFS
  - Versioning large binary assets.
- [ ] OpenProject
  - Larger engineering project management.

### Build and artifact infrastructure

- [ ] Harbor
  - Container image registry.
- [ ] BuildKit
  - Efficient container image building.
- [ ] Skopeo
  - Container image import, export and transfer.
- [ ] Ccache
  - C/C++ compilation caching.

### Automated testing and code quality

- [ ] pre-commit
  - Automated code quality hooks.
- [ ] Ruff
  - Python linting and formatting.
- [ ] Pytest
  - Python testing.
- [ ] GoogleTest
  - C++ testing.
- [ ] CTest
  - CMake test integration.

### Software supply-chain security

- [ ] Trivy
  - Container and dependency security scanning.
- [ ] Syft
  - Software bill of materials generation.
- [ ] Cosign
  - Artifact signing and verification.

### Development interfaces

- [ ] VS Code
- [ ] code-server
  - Browser-based development environment.
- [ ] OpenCode
  - Terminal-based coding agents.
- [ ] Aider
  - AI-assisted coding.

### Private MLOps and CI/CD workflow

- [ ] Developer and local coding agent integration
- [ ] Forgejo repository creation
- [ ] Git push workflows
- [ ] Pull request workflows
- [ ] Automated code review
- [ ] Forgejo Actions Runner integration
- [ ] Automated linting
- [ ] Automated unit testing
- [ ] Automated integration testing
- [ ] Automated build pipelines
- [ ] Versioned container images in Harbor
- [ ] Slurm GPU training integration
- [ ] Slurm benchmark integration
- [ ] DVC dataset versioning
- [ ] DVC model versioning
- [ ] MLflow experiment tracking
- [ ] MLflow model registry
- [ ] ONNX deployment and validation
- [ ] TensorRT deployment and validation
- [ ] Hailo deployment and validation
- [ ] Jetson deployment and validation
- [ ] ROCm deployment and validation

### CI/CD security requirements

- [ ] Create a dedicated CI/CD runner virtual machine.
- [ ] Prevent CI/CD jobs from having unrestricted access to the AI host.
- [ ] Preserve local copies of workflow actions.
- [ ] Preserve base container images.
- [ ] Preserve compilers and build dependencies.
- [ ] Preserve dependency lockfiles.
- [ ] Verify CI/CD pipelines function without internet access.

Forgejo Actions uses workflows similar to GitHub Actions, with a separate runner executing repository code.

Do not grant unrestricted host access to CI/CD runners. Repository jobs can execute arbitrary code.

GitLab, Gitea, Jenkins and Woodpecker are unnecessary alongside the selected Forgejo stack.

---

## 21. SLURM AND HIGH-PERFORMANCE COMPUTING

### Job scheduling and accounting

- [ ] Slurm
  - CPU, GPU and memory resource scheduling.
  - https://slurm.schedmd.com/
- [ ] SlurmDBD
  - Persistent job accounting.
- [ ] MariaDB
  - MySQL-compatible database backend for SlurmDBD.
- [ ] MUNGE
  - Slurm authentication.

### Scientific containerization

- [ ] Apptainer
  - Reproducible scientific containers.

### Distributed computing

- [ ] OpenMPI
  - Distributed computing.
- [ ] UCX
  - High-performance communication.
- [ ] NCCL
  - NVIDIA multi-GPU communication.
- [ ] RCCL
  - AMD multi-GPU communication.

### Hardware topology

- [ ] hwloc
  - Hardware topology analysis.
- [ ] numactl
  - NUMA-aware memory allocation.

### Scientific workflow management

- [ ] Snakemake
  - Reproducible scientific workflows.

### Multi-user research interfaces

- [ ] JupyterHub
  - Multi-user research environments.
- [ ] BatchSpawner
  - Launch JupyterHub sessions through Slurm.
- [ ] Open OnDemand
  - Browser-based HPC access and job management.

### Slurm configuration requirements

- [ ] Configure slurm.conf
- [ ] Configure slurmdbd.conf
- [ ] Configure GPU Generic Resources (GRES)
- [ ] Configure AMD GPU resource types
- [ ] Configure NVIDIA GPU resource types
- [ ] Configure cgroups
- [ ] Configure CPU resource enforcement
- [ ] Configure memory resource enforcement
- [ ] Configure GPU device isolation
- [ ] Configure user accounts
- [ ] Configure job accounting
- [ ] Validate mixed AMD/NVIDIA GPU scheduling
- [ ] Validate Apptainer GPU access
- [ ] Validate job submission and cancellation
- [ ] Validate GPU training jobs
- [ ] Validate LLM inference jobs

### Proposed compute node

- 512 GiB system RAM
- Up to 96 GiB combined physical GPU VRAM, assuming all four GPUs are installed.

| GPU | VRAM | Initial intended purpose |
|---|---|---|
| Radeon Pro R9700 #1 | 32 GiB | Large-model inference |
| Radeon Pro R9700 #2 | 32 GiB | Large-model inference |
| RTX 5080 #1 | 16 GiB | Coding agents and CUDA |
| RTX 5080 #2 | 16 GiB | Coding agents and training |

GPU assignments should remain dynamic rather than permanently reserved.

### Initial RAM allocation

| Resource | Allocation |
|---|---:|
| Host and filesystem headroom | 16 GiB |
| Infrastructure services and VMs | 32 GiB |
| Slurm-managed compute capacity | 464 GiB |
| Total | 512 GiB |

### Example Slurm commands

Request one R9700 for inference:

    srun --gres=gpu:r9700:1 \
         --mem=128G \
         --cpus-per-task=16 \
         --pty bash

Request two R9700s for a large model:

    srun --gres=gpu:r9700:2 \
         --mem=400G \
         --cpus-per-task=24 \
         --pty bash

Request one RTX 5080 for training:

    sbatch --gres=gpu:rtx5080:1 \
           --mem=32G \
           --cpus-per-task=8 \
           train.sh

These commands assume that the relevant GRES resource names have been configured.

MariaDB is an intentional exception to the primary PostgreSQL standard because SlurmDBD requires a MySQL-compatible database.

Slurm supports CPU, GPU and memory scheduling and device isolation through cgroups. Mixed-vendor GPU configurations may require manual device mappings.

Slurm does not automatically pool GPU memory or enable model parallelism between incompatible inference backends.

---

## 22. STORAGE AND DISASTER RECOVERY

### Storage management

- [ ] OpenZFS
  - Storage pools, checksums, compression and snapshots.
- [ ] cryptsetup / LUKS2
  - Full-disk encryption.
- [ ] Sanoid
  - Automated ZFS snapshots.
- [ ] Syncoid
  - ZFS snapshot replication.

### Backup and recovery

- [ ] Restic
  - Encrypted, deduplicated independent backups.
- [ ] PAR2
  - Recovery parity for irreplaceable files.
- [ ] GNU ddrescue
  - Recovery from failing drives.
- [ ] SystemRescue
  - Emergency recovery environment.
- [ ] Clonezilla
  - Operating system and disk images.

### Network storage and file transfers

- [ ] Samba
  - Windows-compatible network shares.
- [ ] NFS
  - Linux network shares.
- [ ] Syncthing
  - File synchronization.
- [ ] Rclone
  - Bulk storage migration.
- [ ] Garage
  - S3-compatible object storage for research artifacts.

### Storage monitoring

- [ ] smartmontools
  - HDD and SSD health monitoring.
- [ ] Scrutiny
  - Storage health dashboard.

### Storage layout

- [ ] /storage/models/
- [ ] /storage/datasets/
- [ ] /storage/knowledge/
- [ ] /storage/source_archive/
- [ ] /storage/packages/
- [ ] /storage/containers/
- [ ] /storage/git/
- [ ] /storage/experiments/
- [ ] /storage/home_directories/
- [ ] /storage/virtual_machines/
- [ ] /storage/databases/
- [ ] /storage/backups/

### Storage configuration tasks

- [ ] Configure encrypted storage volumes.
- [ ] Configure ZFS datasets.
- [ ] Configure snapshot policies.
- [ ] Configure backup policies.
- [ ] Configure physically disconnected backups.
- [ ] Configure integrity verification.
- [ ] Separate immutable model archives from frequently changing databases and virtual machine storage.

---

## 23. NETWORKING AND SECURITY

### Network infrastructure

- [ ] OPNsense
  - Network firewall and segmentation.
- [ ] WireGuard
  - Secure remote access where appropriate.
- [ ] Unbound
  - Local DNS resolution.
- [ ] AdGuard Home
  - DNS filtering.
- [ ] Caddy
  - Internal reverse proxy and HTTPS.
- [ ] chrony
  - Internal time synchronization.

### Authentication and secrets

- [ ] step-ca
  - Private certificate authority.
- [ ] Authentik
  - Centralized authentication and single sign-on.
- [ ] OpenBao
  - Application secrets management.
- [ ] KeePassXC
  - Offline personal password storage.
- [ ] OpenSSH
  - Secure administration.

### Host security

- [ ] nftables
  - Linux host firewall.
- [ ] AppArmor
  - Linux application confinement.
- [ ] Wazuh
  - Security auditing and monitoring.
- [ ] AIDE
  - File integrity monitoring.

### Networking diagnostics

- [ ] Wireshark
  - Network troubleshooting.
- [ ] iperf3
  - Network performance testing.

### Network architecture requirements

- [ ] Separate the general homelab network from the protected AI network.
- [ ] Separate home automation and IoT devices.
- [ ] Configure controlled software and data transfers.
- [ ] Configure internal DNS.
- [ ] Configure internal HTTPS certificates.
- [ ] Configure centralized user authentication.
- [ ] Configure SSH access restrictions.
- [ ] Verify network isolation.
- [ ] Protect the motherboard BMC/IPMI management network.

Strict physical isolation requires separate network paths and controlled transfers, not merely VLANs.

Do not install pfSense alongside OPNsense, Nginx alongside Caddy, or Keycloak alongside Authentik unless a distinct requirement emerges.

---

## 24. OFFLINE SOFTWARE REPOSITORIES

### Package distribution

- [ ] Aptly
  - Ubuntu and Debian package repositories.
- [ ] apt-offline
  - Offline operating system updates.
- [ ] devpi
  - Python package repositories.
- [ ] Verdaccio
  - JavaScript and npm package repositories.
- [ ] Cargo vendor
  - Offline Rust dependencies.
- [ ] Conda local channels
  - Offline Conda packages.
- [ ] vcpkg
  - C/C++ dependency management.

### Container and artifact distribution

- [ ] Harbor
  - OCI and Docker image registry.
- [ ] Harbor offline installer
- [ ] Git LFS
  - Large version-controlled files.
- [ ] Skopeo
  - Offline container transfers.

### External service replacements

| External service | Local replacement |
|---|---|
| GitHub | Forgejo |
| GitHub Actions | Forgejo Actions |
| Docker Hub | Harbor |
| PyPI | devpi |
| npm registry | Verdaccio |
| Ubuntu package servers | Aptly |
| Hugging Face Hub | Local model archive and registry |
| AWS S3 | Garage |
| Google Colab | JupyterHub |
| Weights & Biases | MLflow |

### Offline dependency requirements

- [ ] Preserve workflow actions.
- [ ] Preserve base container images.
- [ ] Preserve compilers.
- [ ] Preserve dependency lockfiles.
- [ ] Preserve installation dependencies.
- [ ] Verify package repositories are usable offline.
- [ ] Verify container images can be imported offline.
- [ ] Verify complete software environments can be rebuilt offline.

A self-hosted CI/CD runner alone does not make a pipeline offline-capable.

---

## 25. HOME AUTOMATION AND INTERNET OF THINGS

### Core home automation

- [ ] Home Assistant OS
  - Central home automation platform.
  - https://www.home-assistant.io/
- [ ] ESPHome
  - Custom ESP32 sensors and controllers.
- [ ] Node-RED
  - Advanced event-driven automation.

### Device connectivity

- [ ] Zigbee2MQTT
  - Zigbee device integration.
- [ ] Eclipse Mosquitto
  - MQTT message broker.
- [ ] Z-Wave JS UI
  - Z-Wave device management.
- [ ] Matter Server
  - Matter device integration.
- [ ] OpenThread Border Router
  - Thread networking.

### Local camera processing

- [ ] Frigate
  - Local AI-based camera monitoring.
- [ ] go2rtc
  - Camera stream management.

### Local voice assistant

- [ ] Piper
  - Local voice synthesis.
- [x] Whisper Large-v3 model
- [ ] faster-whisper
  - Local speech recognition runtime.
- [ ] openWakeWord
  - Local wake-word detection.
- [ ] Wyoming Protocol
  - Distributed voice assistant integration.
- [ ] ESP32 voice satellite configuration.
- [ ] Local LLM integration with Home Assistant.

### Voice assistant processing pipeline

- [ ] Microphone / ESP32 voice satellite
- [ ] openWakeWord wake-word detection
- [ ] Whisper speech-to-text
- [ ] Home Assistant or local LLM intent recognition
- [ ] Authorized smart-home device control
- [ ] Piper text-to-speech

### IoT data collection

- [ ] InfluxDB
  - Long-term sensor data storage.
- [ ] Grafana
  - Historical sensor visualization.

### Home automation projects

- [ ] Lighting automation
- [ ] Thermostat automation
- [ ] Environmental sensors
- [ ] Power monitoring
- [ ] Camera integration
- [ ] Energy usage monitoring
- [ ] Local notifications
- [ ] Custom computer vision services
- [ ] Custom sensor-processing services

### Deployment considerations

- [ ] Initially deploy Home Assistant OS in an isolated virtual machine if needed.
- [ ] Eventually consider a separate low-power Home Assistant computer.
- [ ] Prefer devices and integrations that function locally without vendor cloud connectivity.
- [ ] Ensure routine GPU driver maintenance and AI server reboots do not unnecessarily disrupt household automation.

The Jetson and embedded devices can provide additional local computer vision and sensor-processing capabilities.

---

## 26. MONITORING AND HARDWARE MANAGEMENT

### Infrastructure metrics

- [ ] Prometheus
  - Metrics collection.
- [ ] Grafana
  - Dashboards.
- [ ] Alertmanager
  - System alerts.
- [ ] Node Exporter
  - CPU, RAM and storage metrics.
- [ ] cAdvisor
  - Container resource monitoring.

### Logging and telemetry

- [ ] Grafana Loki
  - Centralized logging.
- [ ] Grafana Alloy
  - Log and telemetry collection.
- [ ] OpenTelemetry
  - Application instrumentation.

### Service monitoring

- [ ] Uptime Kuma
  - Service availability monitoring.
- [ ] ntfy
  - Local system notifications.

### GPU monitoring

- [ ] AMD SMI
  - AMD GPU monitoring.
- [ ] NVIDIA DCGM
  - NVIDIA GPU monitoring where supported.
- [ ] nvtop
  - Interactive GPU monitoring.

### Hardware reliability

- [ ] rasdaemon
  - Hardware reliability and ECC error monitoring.
- [ ] ipmitool
  - Motherboard BMC management.
- [ ] lm-sensors
  - Temperature and voltage monitoring.
- [ ] Network UPS Tools
  - UPS monitoring and safe shutdown.

### Compute scheduling metrics

- [ ] Slurm Exporter
  - Job and compute resource monitoring.

### Monitoring implementation

- [ ] CPU and memory dashboard
- [ ] GPU utilization dashboard
- [ ] LLM inference throughput dashboard
- [ ] Storage health dashboard
- [ ] Container resource dashboard
- [ ] Slurm job dashboard
- [ ] ECC error monitoring
- [ ] Hardware temperature monitoring
- [ ] UPS monitoring
- [ ] Service availability alerts
- [ ] Household energy consumption dashboard

---

## 27. AI SERVICES AND AGENT INFRASTRUCTURE

### Model serving

- [ ] Open WebUI
  - Private multi-user AI interface.
- [ ] LiteLLM
  - Unified model API and request routing.
- [ ] llama.cpp
  - Local GGUF inference.
- [ ] Strata
  - Large-model inference offloading.
- [ ] vLLM
  - High-throughput serving for compatible models.

### Coding agents

- [ ] OpenHands
  - Autonomous software engineering.
- [ ] OpenCode
  - Terminal-based coding agents.
- [ ] Continue
  - IDE-integrated AI.

### Agent orchestration

- [ ] LangGraph
  - Stateful multi-agent orchestration.
- [ ] MCP reference SDKs
  - Local agent tool integration.
- [ ] n8n
  - General application and AI workflow automation.

### MLOps services

- [ ] DVC
  - Model and dataset versioning.
- [ ] MLflow
  - Experiment tracking and model registry.

### RAG services

- [ ] Qdrant
  - Vector database.
- [ ] Docling Serve
  - Document parsing.

### Generative AI services

- [ ] ComfyUI
  - Image, video and multimodal generation.

### Model and agent evaluation

- [ ] Ragas
  - RAG evaluation.
- [ ] lm-evaluation-harness
  - LLM benchmarking.
- [ ] Inspect AI
  - Agent and model evaluation.

### Integration tasks

- [ ] Configure LiteLLM as the central model gateway.
- [ ] Configure Open WebUI multi-user access.
- [ ] Configure AMD inference backends.
- [ ] Configure NVIDIA inference backends.
- [ ] Configure Slurm-managed model inference where practical.
- [ ] Implement model server lifecycle management.
- [ ] Implement model server discovery.
- [ ] Implement model server startup and shutdown.
- [ ] Integrate coding agents with Forgejo.
- [ ] Integrate coding agents with CI/CD.
- [ ] Integrate research experiments with MLflow.
- [ ] Integrate model and dataset versioning with DVC.

LiteLLM does not automatically provision Slurm jobs. A service-management layer or custom integration is required.

---

## 28. OFFLINE KNOWLEDGE MANAGEMENT

### Digital libraries

- [ ] Kiwix Server
  - Offline Wikipedia and educational archives.
- [ ] Calibre
  - Ebook management.
- [ ] Calibre-Web
  - Browser-based digital library.
- [ ] Zotero
  - Research paper and citation management.

### Document management

- [ ] Paperless-ngx
  - Searchable document management.
- [ ] Stirling-PDF
  - PDF manipulation.

### Website preservation

- [ ] ArchiveBox
  - Website preservation.

### Search infrastructure

- [ ] OpenSearch
  - Full-text search infrastructure.
- [ ] Recoll
  - Local file-content search.

### Technical documentation

- [ ] BookStack
  - Personal technical documentation.
- [ ] MkDocs
  - Software documentation generation.

### Knowledge system implementation

- [ ] Configure digital textbook library.
- [ ] Configure scientific paper library.
- [ ] Configure offline Wikipedia access.
- [ ] Configure document indexing.
- [ ] Configure full-text search.
- [ ] Configure semantic vector search.
- [ ] Configure AI-assisted retrieval.
- [ ] Preserve original documents independently of application databases.

This system should provide both traditional document retrieval and AI-assisted RAG. Vector search should not be required for every query.

---

## 29. DATABASES AND DISTRIBUTED INFRASTRUCTURE

### Relational databases

- [ ] PostgreSQL
  - Primary relational database.
- [ ] MariaDB
  - Slurm accounting dependency.
- [ ] SQLite
  - Embedded applications.

### Analytical and time-series databases

- [ ] DuckDB
  - Large-scale local analytical queries.
- [ ] InfluxDB
  - Time-series and IoT data.

### Specialized databases

- [ ] Valkey
  - In-memory caching.
- [ ] Neo4j Community
  - Graph and relationship analysis.
- [ ] Qdrant
  - Vector similarity search.

### Messaging infrastructure

- [ ] NATS
  - General distributed messaging.
- [ ] Mosquitto
  - IoT messaging.
- [ ] Zenoh
  - Robotics and distributed sensor communication.

### Data formats

- [ ] Apache Arrow
  - Columnar data interchange.
- [ ] Apache Parquet
  - Efficient analytical dataset storage.

These are intentionally different database and communication technologies, rather than multiple interchangeable relational databases.

---

## 30. PERSONAL CLOUD AND GENERAL HOMELAB APPLICATIONS

### Personal cloud storage

- [ ] Nextcloud
  - Private cloud storage and collaboration.
- [ ] Immich
  - Private photo storage and recognition.

### Entertainment

- [ ] Jellyfin
  - Media streaming.
- [ ] Navidrome
  - Music streaming.
- [ ] Audiobookshelf
  - Audiobooks and podcasts.

### Personal management

- [ ] Actual Budget
  - Personal finance management.
- [ ] Mealie
  - Recipes and meal planning.

### Information management

- [ ] FreshRSS
  - RSS feed subscriptions.
- [ ] Linkwarden
  - Bookmark preservation.

### Private communications

- [ ] Matrix Synapse
  - Private messaging server.
- [ ] Element
  - Private messaging client.

### Homelab dashboard

- [ ] Homepage
  - Central homelab dashboard.

### Gaming

- [ ] PaperMC
  - Minecraft server.
- [ ] Crafty Controller
  - Minecraft server administration.

---

## 31. HARDWARE TESTING AND ENGINEERING UTILITIES

### Memory and CPU testing

- [ ] Memtest86+
  - Bootable memory validation.
- [ ] stress-ng
  - CPU and memory stress testing.
- [ ] Prime95
  - CPU computational stability.
- [ ] STREAM
  - Memory bandwidth measurement.

### GPU testing

- [ ] ROCm Bandwidth Test
  - AMD GPU bandwidth measurement.
- [ ] gpu-burn
  - NVIDIA GPU stress testing.

### Storage testing

- [ ] fio
  - Storage benchmarking.
- [ ] nvme-cli
  - NVMe management.
- [ ] smartmontools
  - HDD and SSD diagnostics.

### General benchmarking

- [ ] Phoronix Test Suite
  - General performance benchmarking.

### Hardware inventory

- [ ] dmidecode
  - Hardware inventory.
- [ ] pciutils
  - PCIe device enumeration.

### Firmware and recovery

- [ ] fwupd
  - Firmware management.
- [ ] Ventoy
  - Multiboot recovery USB.
- [ ] GParted
  - Partition management.

---

# PART VI: SYSTEM ARCHITECTURE AND DEPLOYMENT

## 32. LOGICAL SYSTEM ARCHITECTURE

### Online staging environment

- [ ] Configure internet-connected staging computer.
- [ ] Configure model acquisition workflow.
- [ ] Configure software acquisition workflow.
- [ ] Configure package acquisition workflow.
- [ ] Configure verification workflow.
- [ ] Configure controlled transfers into the isolated research environment.

### General homelab network

- [ ] Nextcloud
- [ ] Immich
- [ ] Jellyfin
- [ ] Minecraft
- [ ] General-purpose LAN services

### Home automation network

- [ ] Home Assistant
- [ ] MQTT
- [ ] ESPHome
- [ ] Zigbee
- [ ] Z-Wave
- [ ] Frigate
- [ ] Local voice assistant

### Protected EPYC research environment

- [ ] Forgejo and dedicated CI/CD runners
- [ ] Harbor and offline package repositories
- [ ] JupyterHub
- [ ] Slurm and Apptainer
- [ ] CUDA and ROCm
- [ ] Local LLM inference
- [ ] Scientific computing environments
- [ ] Kiwix and Paperless-ngx
- [ ] Qdrant and OpenSearch
- [ ] Offline datasets
- [ ] ZFS and PostgreSQL
- [ ] Prometheus and Grafana
- [ ] Authentication and backup infrastructure

### Backup environment

- [ ] Physically disconnected backup storage
- [ ] Encrypted removable drives
- [ ] Independent recovery environment

Strict network isolation requires physically separate network paths and controlled transfers. VLANs alone do not constitute an air gap.

---

## 33. INITIAL INFRASTRUCTURE RESOURCE BUDGET

| Service group | Initial RAM budget |
|---|---:|
| Forgejo and CI management | 2 GB |
| CI/CD build runner VM | 8 GB |
| Harbor and package repositories | 4 GB |
| Slurm control and accounting | 2 GB |
| Databases | 4 GB |
| Monitoring | 3 GB |
| Authentication and networking | 2 GB |
| Home Assistant VM | 4 GB |
| Knowledge and other services | 3 GB |
| Total | 32 GB |

These are starting allocations, not measured requirements.

Heavy indexing, multiple CI builds, Jupyter sessions and large databases may require additional memory.

Compute-intensive workloads should receive separate resource allocations through Slurm or other appropriate controls.

---

## 34. RECOMMENDED DEPLOYMENT ORDER

### Phase 1: Hardware and operating system

- [ ] Assemble EPYC server.
- [ ] Validate hardware.
- [ ] Test ECC memory.
- [ ] Test storage devices.
- [ ] Install Ubuntu Server.
- [ ] Install and validate firmware.
- [ ] Install AMD GPU drivers.
- [ ] Install NVIDIA GPU drivers where applicable.

### Phase 2: Storage and security

- [ ] Configure encryption.
- [ ] Configure ZFS.
- [ ] Configure backups.
- [ ] Configure network isolation.

### Phase 3: Core infrastructure

- [ ] Configure KVM.
- [ ] Configure Docker.
- [ ] Configure Ansible.
- [ ] Configure monitoring.

### Phase 4: High-performance computing

- [ ] Install Slurm.
- [ ] Configure GPU scheduling.
- [ ] Configure CPU scheduling.
- [ ] Configure memory resource enforcement.
- [ ] Configure job accounting.
- [ ] Validate compute resource isolation.

### Phase 5: Private software development

- [ ] Install Forgejo.
- [ ] Install Forgejo Actions Runner.
- [ ] Configure CI/CD.
- [ ] Install Harbor.
- [ ] Configure offline package repositories.

### Phase 6: Local AI services

- [ ] Configure local LLM inference.
- [ ] Configure LiteLLM.
- [ ] Configure Open WebUI.
- [ ] Configure multi-user AI access.

### Phase 7: Research infrastructure

- [ ] Configure JupyterHub.
- [ ] Configure MLflow.
- [ ] Configure DVC.
- [ ] Configure scientific research environments.

### Phase 8: Home automation

- [ ] Configure Home Assistant.
- [ ] Configure MQTT.
- [ ] Configure Zigbee.
- [ ] Configure ESPHome.
- [ ] Configure local voice assistants.
- [ ] Configure local camera processing.

### Phase 9: Offline knowledge systems

- [ ] Configure knowledge archives.
- [ ] Configure full-text search.
- [ ] Configure vector search.
- [ ] Configure RAG.

### Phase 10: General personal services

- [ ] Configure personal cloud services.
- [ ] Configure entertainment services.
- [ ] Configure personal management applications.
- [ ] Configure private communications.
- [ ] Configure gaming services.

Archive the complete software collection but deploy incrementally. Not every application needs to run continuously.

---

# PART VII: ARCHIVAL REQUIREMENTS

## 35. MODEL AND SOFTWARE PRESERVATION STANDARD

For every model or software package, preserve the following where applicable:

### Model artifacts

- [ ] Model weights
- [ ] Original checkpoints where practical
- [ ] Quantized checkpoints
- [ ] Configuration files
- [ ] Tokenizers
- [ ] Quantization information
- [ ] Calibration datasets
- [ ] Example inference scripts
- [ ] Benchmark results

### Software artifacts

- [ ] Original source code
- [ ] Installable software releases
- [ ] Documentation
- [ ] Licenses
- [ ] Dependency lockfiles
- [ ] Installable dependencies
- [ ] Docker images
- [ ] Repository commit hashes

### Verification artifacts

- [ ] SHA-256 checksums
- [ ] Hardware compatibility notes
- [ ] Repository completeness verification
- [ ] Software installation verification
- [ ] Offline execution verification

---

## 36. STORAGE TARGETS

### Primary storage

- [ ] Initial primary storage: 24 TB
- [ ] Long-term primary storage: 48–64 TB

### Backup storage

- [ ] Separate offline backup storage
- [ ] Encrypted storage drives
- [ ] Multiple copies of irreplaceable files

---

## 37. OUTSTANDING VERIFICATION TASKS

### Model identities and availability

- [ ] Confirm listed LLM quantizations are available.
- [ ] Confirm exact model identity for MKA.
- [ ] Confirm exact model identity for PAN 2.
- [ ] Confirm exact model identity for Thinker WM.
- [ ] Confirm exact model identity for Ming Image.
- [ ] Confirm Qwen 4 Heretic Qq quantization label.
- [ ] Confirm outstanding original computer vision checkpoints.
- [ ] Confirm outstanding computer vision source repositories.

### Compatibility

- [ ] Verify AMD ROCm compatibility.
- [ ] Verify NVIDIA CUDA compatibility.
- [ ] Verify inference backend compatibility.
- [ ] Verify hardware requirements.
- [ ] Verify software licenses.
- [ ] Verify repository completeness.
- [ ] Verify storage requirements.

### Preservation principles

- Listed LLM quantizations are desired targets, not confirmed available releases.
- Q8 is not a lossless replacement for original checkpoints.
- Preserve original checkpoints where practical.
- Preserve source code and all required dependencies.
- Verify that archived software can be installed without internet access.
- Verify that archived models can execute using the preserved inference software.
- Maintain independent, physically disconnected backups.
- Avoid treating RAID, parity or filesystem snapshots as substitutes for independent backups.

# END OF MASTER ARCHIVE
