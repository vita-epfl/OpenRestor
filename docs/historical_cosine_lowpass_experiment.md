# Experimental historical bandwidth low-pass

An opt-in FFT low-pass applies a zero-phase half-cosine transition with randomized cutoff, transition width and floor. The sample rate, actual parameters and peak gain are tracked. The standalone experimental configuration preserves the main branch registry and does not modify frozen v0.1 audio or configurations. The rendering resembles a bandwidth-extension training recipe; parity with its original implementation and perceptual similarity to archive recordings remain to be verified.

Select `configs/degradations/single/v0_1_historical_cosine_experimental.yaml` explicitly to evaluate this preset; it is not yet an official degradation.
