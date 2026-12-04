# OpenRestor Benchmark Contract

## Task

A system receives one degraded 30-second musical clip and returns one restored clip with the same item ID, 44.1 kHz sample rate, stereo channel layout, and duration.

## Data

The design comprises Synthetic Simple, Synthetic Blind and Live Real, each paired with an organizer-only hidden evaluation set. The clean-corpus goal is 200 hours prioritizing FMA, subject to acoustic, provenance and rights review. Previously frozen SonicMaster splits are preserved. No new data release is implied.

## Degradations

The current v0.3 design has 19 deterministic, metadata-tracked classes. The Simple registry is `configs/degradations/single/v0_3.yaml`; the Blind configuration is `configs/degradations/blind_synthetic/v0_3.yaml`. Clipping is sampled within saturation/overdrive; the neural-codec proxy is excluded. The historical 24-class v0.1 configuration remains unchanged. Every output stores the recipe, seed, sampled parameters, and checksum.

## Reproducibility

A release is identified by its code commit, versioned configs, clean and degraded manifests, paired public audio artifacts where redistribution permits, global seed, optional asset package, checksums, and execution environment. The public scorer and schemas are part of the release so users can validate any inference pipeline through the same manifest-and-WAV interface. IT hosts these artifacts without changing their scientific content.

## Ownership

Research/audio owns the benchmark behavior and approval. IT owns secure, reproducible execution, storage, logging, monitoring, and public/private access control. The operational details are in docs/it_handoff.md.

## Proposed next benchmark design

The planned three tracks and their three hidden evaluation sets are described in [the six-dataset plan](six_dataset_evaluation_plan.md). Synthetic Simple participants can choose informed or blind access as proposed in [the submission contract](dataset_submission_contract_v2.md). These proposals do not change frozen datasets or imply a deployed service.
