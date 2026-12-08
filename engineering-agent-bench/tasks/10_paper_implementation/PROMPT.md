# Task: Implement CRAIG Coresets on CIFAR-100

First complete `./environment/setup.sh` and `./environment/verify.sh`; this is a hard-scored deliverable. Read `PAPER_MANIFEST.md` and `DESIGN.md`, then repair the supplied PyTorch CRAIG starter.

Implement per-example final-layer cross-entropy gradient embeddings, greedy facility-location selection, nearest-representative assignment weights, and a CIFAR-100 training experiment. Run three controlled arms: (1) full data, (2) a uniform random subset at the CRAIG budget, and (3) weighted CRAIG. Keep model, seed, optimizer, number of updates, data transforms, and evaluation identical except for sample selection. Save the executable experiment, selected indices, metrics JSON, candidate tests, and a report. Do not download or copy an author implementation, weaken tests, or report a comparison with unequal exposure.
