import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml

from openrestor.degradations.blind import load_blind_config, render_blind_synthetic, sample_chain


class BlindCandidateRenderTests(unittest.TestCase):
    def test_sampling_and_render_are_reproducible(self):
        config, recipes = load_blind_config(Path('configs/degradations/blind_synthetic/v0_3_candidate.yaml'))
        chain = sample_chain('item', 42, config, recipes)
        self.assertEqual(chain, sample_chain('item', 42, config, recipes))
        self.assertEqual(len(chain), len(set(chain)))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'single.yaml').write_text(yaml.safe_dump({'recipes':[{'id':'noise','severity':'test','operations':[{'primitive':'noise_interference','variant':'broadband','parameters':{'snr_db':20}}]}]}))
            (root/'blind.yaml').write_text(yaml.safe_dump({'source_recipe_config':str(root/'single.yaml'),'degradation_count':{'weights':{1:1}}}))
            audio = np.full((4410,2),0.1,dtype=np.float32)
            sf.write(root/'clean.wav',audio,44100)
            (root/'manifest.jsonl').write_text(json.dumps({'id':'item','clean_path':'clean.wav','split':'train','dataset':'fixture'})+'\n')
            args=(root/'manifest.jsonl',root)
            a=render_blind_synthetic(*args,root/'a',root/'blind.yaml',root/'a.jsonl',root/'a-ck.jsonl',42)
            b=render_blind_synthetic(*args,root/'b',root/'blind.yaml',root/'b.jsonl',root/'b-ck.jsonl',42)
            self.assertEqual(a[0]['degradation_chain'],['noise'])
            self.assertEqual(a[0]['degraded_audio_sha256'],b[0]['degraded_audio_sha256'])
