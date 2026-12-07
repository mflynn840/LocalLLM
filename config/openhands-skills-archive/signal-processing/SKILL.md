---
noteId: be8ae4b4ed3111f18cc4bf548aaf502a
tags: []
name: signal-processing
description: Use for signal processing; Record sample rate and units.
---

Record sample rate, units, windowing and expected frequency content. Test a pipeline using known tones, impulses and edge cases, checking filter gain, phase, aliasing and boundary effects. Compare numerical output with an independent reference and report parameter choices.

## Workflow

1. Confirm sample format, endianness, integer scaling, I/Q ordering, sample rate, center frequency, and any dropped samples.
2. For CSV I/Q captures, `openhands-cap iq FILE --i-column I --q-column Q --sample-rate HZ` reports counts, DC offset, power, RMS, and peak magnitude.
3. Compare the measurement against a known synthetic waveform. Use the project's NumPy/SciPy toolchain for FFT, PSD, spectrogram, filters, and constellation plots.
4. Verify units and window/normalization settings when comparing spectra or SNR estimates.

## Verification and failure modes

The helper does not infer SNR because that requires a signal/noise model. Check clipping, DC offset, aliasing, and sample-rate mismatch before attributing artifacts to an algorithm.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
