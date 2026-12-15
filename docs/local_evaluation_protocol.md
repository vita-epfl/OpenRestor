# OpenRestor local evaluation protocol

Participants run their models and compute metrics locally. The working downloads and the planned submission service are described separately below.

## Datasets and tracks

| Dataset | Tracks | Train | Validation | Test | Evaluation |
| --- | --- | ---: | ---: | ---: | ---: |
| Synthetic Simple | Synthetic Simple Informed, Synthetic Simple Blind | 19,279 | 2,403 | 100 | 2,389 |
| Synthetic Multiple Blind | Synthetic Multiple Blind | 19,279 | 2,403 | 100 | 2,389 |
| Live Real | Live Real | — | — | 100 | 500 |

Counts are source excerpts. Synthetic Simple has 19 versions per source, one for each degradation class, with the same data in both Simple tracks. The synthetic datasets share clean references. Each excerpt is 30 seconds at 44.1 kHz in stereo.

- **Train** is for fitting and **Validation** is for tuning and selecting a model.
- **Test** supplies degraded inputs for listening. Restore every applicable item and keep its ID. The benchmark policy is to withhold the matching clean audio. Earlier DASH archives exposed these references, and that exposure must be resolved before relying on the policy for benchmark integrity.
- **Evaluation** is the separate split for local metrics. The synthetic sets are paired with clean references. Live Real is unpaired and its metric protocol is still provisional.

The Simple Informed track may pass the degradation class to the model. Simple Blind and Multiple Blind must withhold the class or degradation details from inference, including any model routing based on the known class. Train and tune on the designated splits, keeping Test and Evaluation outside training and model selection.

## Downloads

Use the [working catalog](https://datasets.epfl.ch/openrestor/index.html) for published synthetic archive links. Download the degraded archives and the matching clean archives for the paired splits. In the [main mockup](https://vita-epfl.github.io/openrestor-site-mockup/#datasets), the sample buttons provide one paired Validation excerpt per synthetic dataset. The complete dataset launchers download the archive lists and exclude clean Test references.

The [Live Real page](https://vita-epfl.github.io/openrestor-site-mockup/#dataset/3) provides Test and Evaluation manifests, reconstruction instructions, and attribution. The script fetches audio from Internet Archive and reconstructs the excerpts locally. The earlier public audio preview predates the split, and its availability must be considered when assessing prior reuse.

## Local results and publication

1. Run inference on Evaluation and use the [scoring guide](phase_3_scoring.md) for compatible paired metrics. Record the dataset, split, configuration, and scorer versions. Live Real needs a separate, validated unpaired protocol.
2. Restore the Test inputs and keep one output per manifest ID, with the same sample rate, duration and channel count. Validate coverage and audio format before uploading.
3. In the planned service, add the locally computed metrics report and restored Test audio to a private versioned model card. A participant chooses whether to publish it. Publishing requires a public code link. Weights and a paper link are optional. Participants may use the [model template](https://github.com/vita-epfl/OpenRestor-audio-restoration-template) or their own local environment.

The listening interface presents one degraded example and two anonymous restorations of that same excerpt. Listeners can prefer A, prefer B, or choose a tie. Listening and participant-reported metrics are displayed separately. File and format checks help establish coverage, while metric provenance is reported separately. The web mockup demonstrates this workflow with sample audio and simulated votes.
