# Candidate v0.3 degradation configuration

The opt-in Simple and Blind candidate configurations define 19 classes. They remove the neural-codec proxy, retain a simulated smartphone capture and group legacy hard clipping as a randomly selected `saturation_overdrive` variant. Blind Synthetic combines zero to three sampled compatible classes. Sampled variants, seed and tracking are retained by the renderer.

The main branch's existing v0.1 registry and datasets remain unchanged; its registry differs from the separate research branch. V0.2 and v0.3 candidate files are development configurations, not released datasets. Assets, quality, rights, class aggregation and metadata withholding need validation before publishing or using scores. Public blind manifests must be produced using an independently verified allowlist and opaque paths; simply removing degradation metadata does not secure hidden test inputs.

## Current v0.3 registry

The 19-class design is selected in `configs/degradations/single/v0_3.yaml` and `configs/degradations/blind_synthetic/v0_3.yaml`. The candidate files remain available as historical development configurations. This selection does not constitute an audio release or legal approval.
