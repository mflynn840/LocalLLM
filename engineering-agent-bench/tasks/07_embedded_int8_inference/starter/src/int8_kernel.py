"""Deliberately flawed integer-only inference utilities."""
from __future__ import annotations


def requantize(accumulator: int, multiplier_q31: int, shift: int, output_zero_point: int) -> int:
    scaled = int(accumulator * (multiplier_q31 / (2**31))) >> shift
    return max(-128, min(127, scaled + output_zero_point))


def conv2d_nchw(image, weights, bias, activation_zero_point: int, padding: int):
    output = []
    for batch in image:
        channels = []
        for channel_weights, channel_bias in zip(weights, bias):
            kernel = channel_weights[0]
            value = channel_bias
            for row, image_row in zip(kernel, batch[0]):
                for weight, activation in zip(row, image_row): value += weight * activation
            channels.append([[value]])
        output.append(channels)
    return output
