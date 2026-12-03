# OpenRestore v0.1 Benchmark Contract

## Task

A system receives one degraded 30-second musical clip and returns one restored clip with the same item ID, 44.1 kHz sample rate, stereo channel layout, and duration.

## Data

Main-track training uses clean SonicMaster originals only. Main-track validation and in-distribution public testing use SonicMaster's supplied validation and test splits; OpenRestore does not re-split them. SDD and MUSDB18-HQ are separately reported public transfer/local-evaluation sets. Official evaluation uses an organizer-only hidden set.

## Degradations

The v0.1 registry contains exactly 24 deterministic, metadata-tracked degradation classes. The canonical recipe file is configs/degradations/single/v0_1.yaml. Every output stores the recipe, seed, sampled parameters, and checksum.

## Reproducibility

A release is identified by its code commit, versioned configs, clean and degraded manifests, paired public audio artifacts where redistribution permits, global seed, optional asset package, checksums, and execution environment. The public scorer and schemas are part of the release so users can validate any inference pipeline through the same manifest-and-WAV interface. IT hosts these artifacts without changing their scientific content.

## Ownership

Research/audio owns the benchmark behavior and approval. IT owns secure, reproducible execution, storage, logging, monitoring, and public/private access control. The operational details are in docs/it_handoff.md.

## Proposed next benchmark design

The planned three tracks and their three hidden evaluation sets are described in [the six-dataset plan](six_dataset_evaluation_plan.md). Synthetic Simple participants can choose informed or blind access as proposed in [the submission contract](dataset_submission_contract_v2.md). These proposals do not change frozen datasets or imply a deployed service.
