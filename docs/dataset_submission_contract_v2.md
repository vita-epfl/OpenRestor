# Dataset-specific submission contract — proposed v2

> Historical proposal. See the [local evaluation protocol](local_evaluation_protocol.md) for the current workflow.

This is a proposed interface, not a deployed website, hosted evaluation runner, or approved leaderboard. Local helpers and a template are available, but do not implement the hosted service. Historical v0.1 manifests and releases remain unchanged. Three organizer-only hidden sets (datasets 4–6) correspond respectively to the three participant-facing tracks; see [the six-dataset evaluation plan](six_dataset_evaluation_plan.md). Their hosted execution and leaderboard policy remain to be implemented.

A participant may choose any subset of the three datasets. Each dataset has a separate submission manifest, container/image, and model version; participants may submit to one, two or all three. An image can contain a single general model or a bundle of models with a routing program. No model weights or submission code are published by this contract.

| Dataset | `dataset` value | Inference metadata | Coverage |
| --- | --- | --- | --- |
| Synthetic Simple | `synthetic_simple` | Declared `informed`: `degradation_class` per item; declared `blind`: no class | Informed: full or partial; blind: full |
| Blind-Synthetic | `blind_synthetic` | No degradation class, recipe, chain, parameters or revealing IDs/paths | Full |
| Blind-Real | `blind_real` | No degradation labels or revealing IDs/paths | Full |

For Synthetic Simple the submitter must choose `degradation_access: informed` or `blind`. The upload UI should show a checkbox “Evaluate without the degradation class” mapped to `blind`; the server, not the container, enforces this using a filtered input manifest. Rank and label informed and blind runs separately, including specialist and general models in the declared information-access category. Model architecture itself is not inferred from this choice. A blind submission covers all classes to prevent selective class evaluation. For Synthetic Simple, an informed submission that declares `coverage: partial` must list the nonempty strict subset in `supported_classes`. Full coverage omits that field or lists every class of the selected benchmark version. Validation must use that version's actual registry; the current main and separate research branch have different v0.1 registries, and a 19-class v0.3 candidate is available as an opt-in configuration. The release must explicitly pin and validate the chosen registry. Partial systems are evaluated and reported only on their declared classes, labeled with coverage, and must never be included in a full-coverage global ranking. Actual leaderboard and scoring enforcement remains to be implemented by the hosted platform. No recommendation to exclude missing classes from a full score is implied.

A bundle with 19 specialist models can route on `degradation_class` for Synthetic Simple. On blind tracks, no true class is exposed, and any classifier or routing must use the audio itself. A model trained on exact public evaluation audio is not an independent hidden test; data leakage checks still apply.

## Input preparation and privacy boundary

`openrestor.submissions.dataset_contract` validates dataset/coverage selections, filters declared partial classes, and builds inference rows with a strict allowlist: opaque `id`, opaque `degraded_path`, `sample_rate`, `channels`, `duration_seconds`, and, for informed Synthetic Simple only, `degradation_class`. The organizer supplies a securely generated secret of at least 32 random bytes per evaluation run. HMAC-generated IDs and filenames hide labels and source identifiers; store the returned original-ID/path mapping privately for scoring. Copy or otherwise materialize each input audio at its opaque inference path before starting the participant container, after validating the source path and restricting it to the authorized input root. This module does not perform the copy, start containers or prove that audio content itself contains no information about the defect.

The organizer must expose only the allowlisted manifest and audio to untrusted code, not clean references, source manifests, mappings, seeds, recipe chains, parameters, source IDs, revealing paths or original archive names. This must be verified end-to-end in the actual runner, including logs and environment. A guard inside participant-editable code is a convenience, not a security boundary. Dataset and selected coverage must be authorized and audited server-side.

## Template

The local participant-container template is in `docker/participant_template_v2/`. Set `OPENRESTORE_DATASET` to the selected dataset alongside the existing input/output path variables. The template passes only approved metadata to `restore`, and `MODEL_BY_DEGRADATION` illustrates optional class-based routing. It fails if a specialist mapping lacks the requested class, or if a known degradation field is present for a blind dataset. The identity path is a smoke test, not a restoration model. Build recipes, weights, versions, dependencies and resource requirements still need to be handled by the submitter and eventual service.

`schemas/submission_manifest_v2.schema.json` is a proposal independent of the older schema. Dataset-specific class membership and coverage must also be checked against the versioned registry; JSON Schema alone does not know the versioned registry. Network isolation, authenticated upload, image integrity, privacy, persistence, resource limits, HREC/IT approval and site implementation remain separate work.

## Incomplete or invalid restoration

Every selected input must yield exactly one valid restoration with the expected ID, duration, sample rate, channel count and finite samples. Missing, duplicate, unknown, unreadable or invalid outputs make the run incomplete or failed and prevent an official full score; retain a diagnostic failure report. Do not average only successful items as if the run were complete, substitute clean audio or silently retry selectively. Partial Synthetic Simple coverage is declared and filtered before evaluation and remains a separate category; missing outputs inside that selected subset still fail. Infrastructure-versus-model failure and whole-run retry policy remain to be defined by organizers. The paired scorer rejects errors, and the local Blind-Real CLI writes a failure report and exits nonzero when incomplete; enforcement must still be verified in the hosted service. The hosted runner and leaderboard still need to enforce the policy.
