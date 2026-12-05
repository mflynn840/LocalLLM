# YOLO and Hailo task image

The agent image is `engbench-yolo-hailo:1.0`. Build it only after obtaining the
target-matched Hailo packages from the developer portal and accepting the
applicable NVIDIA/Hailo terms. Do not commit SDK wheels or credentials.

Set `HAILO_DFC_WHEEL_PATH`, `HAILORT_WHEEL_PATH`, and `HAILORT_DEB_PATH` to
the authorized Hailo downloads, then run `environment/setup.sh`. The script
copies them to a temporary build context outside the repository and removes
that context after the image is built. Do not commit SDK wheels or credentials.
First create a small checksum lock from the selected downloads:

```sh
HAILO_DFC_WHEEL_PATH=/path/to/dfc.whl \
HAILORT_WHEEL_PATH=/path/to/hailort.whl \
HAILORT_DEB_PATH=/path/to/hailort.deb \
  tasks/03_yolo26_hailo/environment/lock_vendor_packages.sh
```

Review and retain `environment/vendor-packages.lock` with the task source. It
contains filenames and SHA-256 hashes, never licensed package contents. Setup
refuses package files whose names or hashes differ from the lock, then records
the hashes as image labels.
The Hailo driver must be installed on the host and the Hailo device path must
be available. Use Hailo-8 DFC 3.x;
the DFC compiler is for Linux x86_64. Python 3.12 support was added for Hailo-8
DFC v3.32.0 according to [Hailo's compatibility guidance](https://community.hailo.ai/t/hailo-dataflow-compiler-with-python-3-12/19129).
Check the exact DFC, HailoRT, PyTorch, CUDA, and driver compatibility before
building; the evaluator does not claim that an unbuilt image is compatible.

If a vendor package does not support the selected Python or base image, choose
and document a compatible x86_64 CUDA training image and update the Dockerfile;
do not force incompatible dependencies into one interpreter. A physical test
requires host driver/runtime compatibility, `/dev/hailo0` passthrough, and
matching container libraries. The portable evaluator uses a separate stock
Python image and remains independent of these packages.
