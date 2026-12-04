# Experimental historical bandwidth low-pass

An opt-in FFT low-pass applies a zero-phase half-cosine transition with randomized cutoff, transition width and floor. The sample rate, actual parameters and peak gain are tracked. The standalone experimental configuration preserves the main branch registry and does not modify frozen v0.1 audio or configurations. The rendering resembles a bandwidth-extension training recipe; parity with its original implementation and perceptual similarity to archive recordings remain to be verified.

Select `configs/degradations/single/v0_1_historical_cosine_experimental.yaml` explicitly to evaluate this preset; it is not yet an official degradation.

## Parameters and limitations

The preset uses a real non-negative FFT amplitude mask: unity below the cutoff, a half-cosine transition, and a fixed stopband floor. Default cutoff is 3,000–7,500 Hz. The transition width is chosen from 12–24% or 30–55% of the cutoff, with equal probability as an experimental assumption; floor is -105 to -75 dB. Actual sampled values and peak-limiting gain are recorded. The same mask is applied separately to each channel; full-clip FFT filtering has circular boundary effects and does not add other archival defects.

## Nineteen-class candidate experiment

The opt-in `configs/degradations/single/v0_3_historical_cosine_experimental.yaml` and `configs/degradations/blind_synthetic/v0_3_historical_cosine_experimental.yaml` apply this preset within the 19-class v0.3 candidate for Single and Blind renders. The Blind configuration reads the same Single recipes. This differs from the older uncommitted 21-class v0.1 research-branch experiment and must not be treated as bitwise equivalent. Both standard v0.3 candidate configs remain unchanged. No dataset release or bulk render is implied.

Before adoption, compare the implementation numerically against the original LoRA code, confirm the intended narrow/wide sampling weights and evaluate representative listening examples under applicable rights.
