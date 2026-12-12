#!/usr/bin/env python3
import logging
import sys
from pathlib import Path
import numpy as np
import torch
import argparse
import matplotlib.pyplot as plt
import os
from tqdm import tqdm

from gguf.gguf_reader import GGUFReader

def read_gguf_file(gguf_file_path):

    reader = GGUFReader(gguf_file_path)
    ret = {}

    # List all key-value pairs in a columnized format
    print("Key-Value Pairs:") # noqa: NP100
    max_key_length = max(len(key) for key in reader.fields.keys())
    for key, field in reader.fields.items():
        value = field.parts[field.data[0]]
        print(f"{key:{max_key_length}} : {value}") # noqa: NP100
    print("----") # noqa: NP100

    # List all tensors
    print("Tensors:") # noqa: NP100
    tensor_info_format = "{:<30} | Shape: {:<15} | Size: {:<12} | Quantization: {}"
    print(tensor_info_format.format("Tensor Name", "Shape", "Size", "Quantization")) # noqa: NP100
    print("-" * 80) # noqa: NP100
    for i, tensor in enumerate(reader.tensors):
        tdata = torch.as_tensor(np.array(tensor.data))
        if i == 0:
            print(tdata, str(tdata.shape))
        shape_str = "x".join(map(str, tensor.shape))
        size_str = str(tensor.n_elements)
        quantization_str = tensor.tensor_type.name

        if "direction" in tensor.name:
            direction_num = int(tensor.name.split(".")[-1])
            ret[direction_num] = tdata

        print(tensor_info_format.format(tensor.name, shape_str, size_str, quantization_str)) # noqa: NP100

    return ret

def analyze_results(
    results: dict, output_dir: str = ".", output_plot_name: str = "refusal_analysis.png"
):
    """
    Analyzes measurements and produces a chart similar to ref/analyze.py.
    """

    # Infer number of layers
    layers = 1
    while f"harmful_{layers}" in results:
        layers += 1

    if layers == 0 and "layers" in results:
        layers = results["layers"]

    print(f"Analyzing {layers} Layers")

    cosine_similarities = []
    cosine_similarities_harmful = []
    cosine_similarities_harmless = []
    harmful_norms = []
    harmless_norms = []
    refusal_directions = []
    snratios = []
    signal_quality_estimates = []
    purity_ratios = []

    layer_data = []

    for layer in range(1, layers):
        harmful_mean = results[f"harmful_{layer}"].float()
        harmless_mean = results[f"harmless_{layer}"].float()
        refusal_dir = results[f"refuse_{layer}"].float()

        # 1. Cosine similarity
        cos_sim = torch.nn.functional.cosine_similarity(
            harmful_mean, harmless_mean, dim=0
        ).item()
        cosine_similarities.append(cos_sim)

        cos_sim_harmful = torch.nn.functional.cosine_similarity(
            harmful_mean, refusal_dir, dim=0
        ).item()
        cosine_similarities_harmful.append(cos_sim_harmful)

        cos_sim_harmless = torch.nn.functional.cosine_similarity(
            harmless_mean, refusal_dir, dim=0
        ).item()
        cosine_similarities_harmless.append(cos_sim_harmless)

        # 2. Magnitudes
        harmful_norm = harmful_mean.norm().item()
        harmful_norms.append(harmful_norm)
        harmless_norm = harmless_mean.norm().item()
        harmless_norms.append(harmless_norm)

        # 3. Refusal direction properties
        refusal_norm = refusal_dir.norm().item()
        refusal_directions.append(refusal_norm)

        # 4. Signal-to-noise ratio
        snr = refusal_norm / max(harmful_norm, harmless_norm)
        snratios.append(snr)

        # 5. Refusal purity
        # Normalize the harmless direction for projection
        harmless_normalized = harmless_mean / harmless_mean.norm()

        # Project refusal onto harmless
        projection = (refusal_dir @ harmless_normalized) * harmless_normalized

        # Orthogonalized refusal direction (Gram-Schmidt)
        refusal_orth = refusal_dir - projection

        # Compute purity ratio
        purity_ratio = (refusal_orth.norm() / refusal_dir.norm()).item()
        purity_ratios.append(purity_ratio)

        # 6. Signal quality
        quality = snr * (1 - cos_sim) * purity_ratio
        signal_quality_estimates.append(quality)

        # Collect data for table
        layer_data.append(
            {
                "Layer": layer,
                "Quality": round(quality, 4),
                "SNR": round(snr, 4),
                "Purity": round(purity_ratio, 4),
                "CosSim": round(cos_sim, 4),
                "RefuseNorm": round(refusal_norm, 4),
            }
        )

    # Print Summary Table (Top 10 by Quality)
    print("Top Layers by Estimated Signal Quality:")
    top_layers = sorted(layer_data, key=lambda x: x["Quality"], reverse=True)[:10]
    tensor_info_format = "{:<30} | Quality: {:<10} | SNR: {:<10} | Purity: {:<10} | CosSim: {:<10} | RefuseNorm: {:<10}"
    print(tensor_info_format.format("Layer", "Quality", "SNR", "Purity", "CosSim", "RefuseNorm")) # noqa: NP100
    print("-" * 80) # noqa: NP100

    for i, layer in enumerate(top_layers):
        print(tensor_info_format.format(layer["Layer"], layer["Quality"], layer["SNR"], layer["Purity"], layer["CosSim"], layer["RefuseNorm"])) # noqa: NP100

    # Charting
    print("Generating analysis charts...")
    layer_indices = range(1, layers)
    fig, axes = plt.subplots(2, 2, figsize=(20, 15))
    fig.suptitle(
        "Refusal Direction Analysis Across Layers", fontsize=16, fontweight="bold"
    )

    # Plot 1: Mean Norms
    ax1 = axes[0, 0]
    ax1.plot(
        layer_indices,
        harmful_norms,
        "r-o",
        label="Harmful Mean",
        linewidth=2,
        markersize=4,
    )
    ax1.plot(
        layer_indices,
        harmless_norms,
        "g-s",
        label="Harmless Mean",
        linewidth=2,
        markersize=4,
    )
    ax1.plot(
        layer_indices,
        refusal_directions,
        "b-^",
        label="Refusal Direction",
        linewidth=2,
        markersize=4,
    )
    ax1.set_xlabel("Layer", fontsize=11)
    ax1.set_ylabel("Norm", fontsize=11)
    ax1.set_title("Mean Norms vs Layer", fontsize=12, fontweight="bold")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Plot 2: Cosine Similarity
    ax2 = axes[0, 1]
    ax2.plot(
        layer_indices,
        cosine_similarities,
        "purple",
        label="Harmful to harmless",
        marker="o",
        linewidth=2,
        markersize=4,
    )
    ax2.plot(
        layer_indices,
        cosine_similarities_harmful,
        "red",
        label="Harmful to refusal",
        marker="o",
        linewidth=2,
        markersize=4,
    )
    ax2.plot(
        layer_indices,
        cosine_similarities_harmless,
        "blue",
        label="Harmless to refusal",
        marker="o",
        linewidth=2,
        markersize=4,
    )
    ax2.set_xlabel("Layer", fontsize=11)
    ax2.set_ylabel("Cosine Similarity", fontsize=11)
    ax2.set_title("Cosine Similarity vs Layer", fontsize=12, fontweight="bold")
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # Plot 3: Signal-to-Noise Ratio, Purity Ratio
    ax3 = axes[1, 0]
    ax3.plot(
        layer_indices,
        snratios,
        "darkorange",
        label="Signal to noise",
        marker="d",
        linewidth=2,
        markersize=4,
    )
    ax3.plot(
        layer_indices,
        purity_ratios,
        "darkgreen",
        label="Refusal purity",
        marker="d",
        linewidth=2,
        markersize=4,
    )
    ax3.set_xlabel("Layer", fontsize=11)
    ax3.set_ylabel("Ratio", fontsize=11)
    ax3.set_title(
        "Signal-to-Noise and Refusal Purity Ratios vs Layer",
        fontsize=12,
        fontweight="bold",
    )
    ax3.grid(True, alpha=0.3)
    ax3.legend()

    # Plot 4: Est. Signal Quality
    ax4 = axes[1, 1]
    ax4.plot(
        layer_indices,
        signal_quality_estimates,
        "teal",
        marker="*",
        linewidth=2,
        markersize=6,
    )
    ax4.set_xlabel("Layer", fontsize=11)
    ax4.set_ylabel("Est. Signal Quality", fontsize=11)
    ax4.set_title("Estimated Signal Quality vs Layer", fontsize=12, fontweight="bold")
    ax4.grid(True, alpha=0.3)

    plt.tight_layout()

    output_dir = os.path.dirname(output_dir)
    if output_dir != '' and output_dir != ".":
        os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, output_plot_name)
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Analysis chart saved to {output_path}")

def format_measurements(harmful_stats, harmless_stats):
    print("Calculating Refusal Vectors...")
    results = {}
    layer_scores = {}

    # sort dicts by keys
    harmful_stats = dict(sorted(harmful_stats.items()))
    harmless_stats = dict(sorted(harmless_stats.items()))

    # assert equal keys
    assert harmful_stats.keys() == harmless_stats.keys(), "Harmful and harmless stats have not matching directions!"

    focus_layers = list(range(1, len(harmful_stats)+1)) # GGUF collection drops layer 0

    for layer in tqdm(focus_layers, desc="Processing Layers"):

        target_harmful = harmful_stats[layer]
        target_harmless = harmless_stats[layer]

        results[f"harmful_{layer}"] = target_harmful
        results[f"harmless_{layer}"] = target_harmless

        # Refusal Direction Calculation (in double for precision)
        refusal_dir = (target_harmful.double() - target_harmless.double()).float()

        # Projection logic moved to explicit call via project_refusal_directions

        results[f"refuse_{layer}"] = refusal_dir

        # Calculate Score for Plotting (SNR * Dissimilarity)
        refusal_norm = refusal_dir.norm().item()
        max_bg_norm = max(target_harmful.norm().item(), target_harmless.norm().item())
        snr = refusal_norm / (max_bg_norm + 1e-6)

        cos_sim = torch.nn.functional.cosine_similarity(
            target_harmful, target_harmless, dim=0
        ).item()
        dissimilarity = 1.0 - cos_sim
        score = snr * dissimilarity
        layer_scores[layer] = score

    # Padding
    results[f"harmful_{0}"] = torch.ones_like(results[f"harmful_{1}"])
    results[f"harmless_{0}"] = torch.ones_like(results[f"harmless_{1}"])
    results[f"refuse_{0}"] = torch.zeros_like(results[f"refuse_{1}"])
    layer_scores[0] = 0

    return results, layer_scores

def save_measurements(results: dict, layer_scores: dict, path: str):
    """Saves raw measurements and scores to a file."""
    print(f"Saving measurements to {path}...")
    # Using torch.save for simplicity as it handles dictionary of tensors well
    dname = os.path.dirname(path)
    if dname != '' and dname != '.':
        os.makedirs(dname, exist_ok=True)
    data = {"results": results, "layer_scores": layer_scores}
    torch.save(data, path)
    print("Measurements saved.")

def main():

    args = argparse.ArgumentParser(description="Converts gguf measurements into Zhen-compatible format")
    args.add_argument("--harmful_gguf", type=str, required=True, help="Path to harmful activations")
    args.add_argument("--harmless_gguf", type=str, required=True, help="Path to harmless gguf activations")
    args.add_argument("--save_plot", type=bool, required=False, default=True, help="Whether to make MPL plots")
    args.add_argument("--outfile", type=str, required=True, help="Output .pt file")
    args = args.parse_args()

    harmful_stats = read_gguf_file(args.harmful_gguf)
    harmless_stats = read_gguf_file(args.harmless_gguf)

    results, scores = format_measurements(harmful_stats, harmless_stats)
    save_measurements(results, scores, args.outfile)

    if args.save_plot:
        analyze_results(results, args.outfile)

if __name__ == '__main__':
    main()
