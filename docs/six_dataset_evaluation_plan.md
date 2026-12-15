# Six-dataset benchmark and live-real evaluation plan — 2026-12-03

> Historical proposal. See the [local evaluation protocol](local_evaluation_protocol.md) for the current workflow.

## Dataset structure

Three participant-facing tracks each have a separate organizer-controlled hidden evaluation dataset. Numbers are conceptual dataset IDs, not new submission API values. All six are planned; availability, approvals, technical implementation, and release status must be tracked separately.

| ID | Dataset | Role | Clean reference | Access and inference metadata |
| --- | --- | --- | --- | --- |
| 1 | Synthetic Simple | Participant-facing train / validation / test | Paired | Release subject to source rights; class provided only to informed submissions; blind mode withholds it |
| 2 | Synthetic Blind | Participant-facing train / validation / test | Paired | Release subject to source rights; degradation details withheld at blind inference |
| 3 | Live Real / Blind-Real | Participant-facing real-degradation test | Generally none | Release subject to source rights; no degradation labels |
| 4 | Hidden Synthetic Simple | Organizer-only hidden test for track 1 | Paired, organizer only | Same track 1 submission; class supplied only to informed submissions; item identity and clean reference hidden |
| 5 | Hidden Synthetic Blind | Organizer-only hidden test for track 2 | Paired, organizer only | Same track 2 submission; no class, recipe or parameters |
| 6 | Hidden Live Real | Organizer-only hidden test for track 3 | Normally none | Same track 3 submission; no degradation labels |

One submission per selected track remains the proposed participant contract: `synthetic_simple`, `blind_synthetic`, or `blind_real`. The corresponding hidden test is evaluated as part of that track; its leaderboard presentation and weighting remain to be defined. No extra submission endpoint or data release is implemented by this plan.

Hidden synthetic sets require independent clean sources and held-out segments, source/artist and acoustic-near-duplicate checks against public splits, frozen tests and known benchmarks, plus appropriate rights. Keep clean references, source lists, mapping, degradation parameters and hidden audio private; class is supplied on hidden Synthetic Simple only for informed submissions, as in its public counterpart. Hidden Live Real is intended to include diverse genuinely degraded concert or live recordings found on YouTube and/or equivalent sources. Plan private manifests with provenance, source identifiers, dates, evidence of rights, live status, selection and deduplication decisions. Being private does not itself authorize downloading, automated access, storage, evaluation, public score disclosure or publication. YouTube's terms restrict downloading and automated access, subject to applicable permissions and law; ask EPFL Legal to assess a compliant acquisition route and relevant rights, or use an authorized source. No scraping or download has been performed or approved by this plan. Verify output and ranking disclosure policy as well as copyright and applicable third-party terms.

## Live-real: quality and content preservation are different questions

Without a paired clean performance, no metric directly measures fidelity to the unknown clean performance. The original degraded input is nevertheless a reference for checking changes to the performance itself. An identity system gets maximal similarity while performing no restoration; it is a necessary control, not a good restoration score.

- **Perceptual quality:** candidate reference-free music quality metrics and distribution-level MAD/KAD against a documented, separate clean collection, interpreted with domain mismatch and uncertainty; a limited listening study compares input and outputs for perceived quality and artifacts. MAD/KAD are population metrics, not per-track fidelity metrics.
- **Preservation indicators:** compare original and restored audio with audio-audio embedding cosine similarity from a fixed CLAP checkpoint and a fixed music-oriented MERT checkpoint. Specify checkpoint/license, preprocessing, pooling, sampling rate, window/hop, alignment, aggregation, and uncertainty. This is an experimental diagnostic: neither embedding similarity nor a high score proves preservation of notes, voice, lyrics, timing or timbre; it may also reward retention of noise or penalize successful restoration. CLAP normally also supports audio-text scoring; this proposal uses audio embeddings on both sides. MERT representations were developed for music understanding, not validated here as a restoration fidelity metric.
- **Complementary diagnostics:** temporal correspondence, onset/beat and pitch/chroma comparisons, and carefully interpreted spectral measures against the input. Such scores may penalize legitimate changes; no single metric is a ground-truth score.
- **Validation before scoring:** use held-out synthetic audio with known clean targets plus manually reviewed real examples. Include identity, strong denoising/bandwidth extension, deletion/muting, time shift, pitch change and wrong-source controls. Evaluate whether metrics detect musical-content damage while tolerating intended restoration. Report separate quality and preservation results and uncertainty; do not combine into a ranking or define thresholds before validation.

References: [MERT paper](https://arxiv.org/abs/2306.00107), [LAION CLAP implementation](https://github.com/LAION-AI/CLAP), [YouTube terms](https://www.youtube.com/static?template=terms). These describe the models and platform terms; they do not validate the proposed preservation metric for OpenRestor.

## Security and implementation status

Local submission helpers support the three track IDs and opaque item names; they are not a deployed evaluation service. Before hidden evaluation, implement and verify separate restricted storage, server-side track-to-hidden-set mapping, container isolation, no network, bounded output/logs and audit. Participant code receives the input audio to restore, so withholding filenames and references alone does not guarantee secrecy or prevent exfiltration via outputs. Establish rights-aware handling and publication rules. No hidden audio, web endpoint, ranking or metric implementation is created by this document.

## Experimental preservation diagnostic

For Live Real, assess musical-content preservation through listening to a representative sample against the degraded input. Without a matched clean recording this cannot measure fidelity to the unknown clean performance. CLAP input/output similarity may be explored internally after validation, but is not planned as an official fidelity metric. Identity, deletion and other content-damaging controls are essential; quality must be assessed separately. A local experimental implementation is described in [Live Real evaluation](live_real_evaluation_experimental.md); it is not a deployed scoring service.
