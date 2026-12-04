# OpenRestor website and evaluation — discussion with ENAC IT

This is a discussion brief for the research team and ENAC IT, not a description of already deployed functionality. The development website is <https://openrestor-dev.epfl.ch/datasets>. Final design, access, security and personal-data handling must be agreed with the responsible EPFL teams.

## Participant journey

- Select one or more of the three tracks: Synthetic Simple, Synthetic Blind and Live Real. Each chosen track has a distinct submission; one image may contain one model or a bundle of models and routing code.
- On Synthetic Simple, offer a checkbox: **“Evaluate without providing the degradation class”**. Unchecked means `informed`; checked means `blind`. Enforce this on the organizer side: blind inputs must not expose class names through metadata, filenames, paths, logs or environment variables. A blind system may choose its own model using the audio.
- An informed submission may declare full coverage or selected degradation classes. Blind submissions currently require full coverage. Indicate coverage and selected benchmark version clearly, with validation against that version's registry.
- Agree how participants provide container images, code and weights, compatible hardware/dependencies and model versions, and how the site reports status and meaningful failure messages. The local interface proposal is described in [the dataset submission contract](dataset_submission_contract_v2.md).

## Results and hidden evaluation

- Each track has its own organizer-only hidden test set (datasets 4–6 in [the six-dataset plan](six_dataset_evaluation_plan.md)). Agree how to link each submission to the right test set and version. On Synthetic Simple the informed mode receives the class; blind mode does not.
- Show informed and blind Simple results in separate categories. Mark partial coverage and compare it separately from full coverage. Agree per-class reporting, publication approval, versioning and ranking policy; none is deployed by this document.
- Require one valid output per selected item. Missing, duplicate, invalid or unreadable outputs result in an incomplete/failed run, never a full score averaged over successful items alone. Distinguish model failure from infrastructure failure and agree a whole-run retry policy.
- Live Real quality and musical-content preservation are assessed separately. Preservation will be studied by listening to an appropriately sampled set against the degraded input; no official clean-reference fidelity metric is planned for unpaired Live Real. Final study protocol and approvals remain open.

## Data, operations and security

- Agree authenticated upload, access permissions, infrastructure on RCP, storage, backups, retention and deletion in consultation with the DPO and HREC process. Do not publish submitted code or weights by default.
- Isolate participant containers, disable unnecessary network access, enforce resource and time limits, pin image digests, and control output files and logs. Participant code must receive degraded test audio; restricted mounts and redacted paths alone cannot guarantee that a malicious container will not attempt to encode or leak it through outputs.
- Keep hidden clean references, source metadata, mapping keys and unrelated items outside the participant container. Decide how staff review and release outputs and scores without exposing confidential audio, and how datasets and model versions are audited.
- Confirm which dataset downloads and metadata can be displayed, and what source attributions and restrictions the website must show. YouTube-derived or other third-party content requires separately verified access, rights and applicable conditions; a private dataset is not automatically authorized.
