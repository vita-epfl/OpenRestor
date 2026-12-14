# OpenRestor Benchmark Contract

## Task

A system receives one degraded 30-second musical clip and returns one restored clip with the same item ID, 44.1 kHz sample rate, stereo channel layout, and duration.

## Data

The working design has three datasets and four tracks. The two Synthetic Simple tracks share the same data. Use the [local evaluation protocol](local_evaluation_protocol.md) for current releases, split roles, download instructions and evaluation rules.

## Degradations

The current v0.3 design has 19 deterministic, metadata-tracked classes. The Simple registry is `configs/degradations/single/v0_3.yaml`; the Blind configuration is `configs/degradations/blind_synthetic/v0_3.yaml`. Clipping is sampled within saturation/overdrive; the neural-codec proxy is excluded. The historical 24-class v0.1 configuration remains unchanged. Every output stores the recipe, seed, sampled parameters, and checksum.

## Reproducibility

A release is identified by its code commit, versioned configs, clean and degraded manifests, paired public audio artifacts where redistribution permits, global seed, optional asset package, checksums, and execution environment. The public scorer and schemas are part of the release so users can validate any inference pipeline through the same manifest-and-WAV interface. IT hosts these artifacts without changing their scientific content.

## Ownership

Research/audio owns the benchmark behavior and approval. IT owns secure, reproducible execution, storage, logging, monitoring, and public/private access control. The operational details are in docs/it_handoff.md.

## Participant results

Participants use the Evaluation split to compute metrics locally and the Test split to produce audio for listening. The [local evaluation protocol](local_evaluation_protocol.md) describes the planned result and publication workflow.
