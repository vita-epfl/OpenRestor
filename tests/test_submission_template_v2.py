import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import soundfile as sf

TEMPLATE=Path(__file__).resolve().parents[1] / 'docker/participant_template_v2'

class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(TEMPLATE))
        spec=importlib.util.spec_from_file_location('openrestor_template_model',TEMPLATE/'model.py')
        cls.model=importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.model)
        with patch.dict(sys.modules,{'model':cls.model}):
            spec=importlib.util.spec_from_file_location('openrestor_template_runner',TEMPLATE/'run_inference.py')
            cls.runner=importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.runner)

    @classmethod
    def tearDownClass(cls): sys.path.remove(str(TEMPLATE))

    def test_dispatch_and_blind_enforcement(self):
        audio=np.ones((10,2),dtype=np.float32)
        self.model.MODEL_BY_DEGRADATION={'lowpass':lambda a,s:a*0.5,'clipping':lambda a,s:a*0.25}
        self.addCleanup(self.model.MODEL_BY_DEGRADATION.clear)
        low=self.model.restore(audio,44100,{'degradation_class':'lowpass'})
        clip=self.model.restore(audio,44100,{'degradation_class':'clipping'})
        np.testing.assert_allclose(low,audio*0.5);np.testing.assert_allclose(clip,audio*0.25)
        with self.assertRaises(ValueError): self.model.restore(audio,44100,{})
        with self.assertRaises(ValueError): self.model.restore(audio,44100,{'degradation_class':'noise'})
        self.model.MODEL_BY_DEGRADATION.clear()
        row={'id':'a','sample_rate':44100,'channels':2,'duration_seconds':30,'degradation_class':'lowpass','clean_path':'secret'}
        meta=self.runner.participant_metadata(row,'synthetic_simple','informed')
        self.assertEqual(meta['degradation_class'],'lowpass');self.assertNotIn('clean_path',meta)
        with self.assertRaises(ValueError): self.runner.participant_metadata(row,'synthetic_simple','blind')
        blind_row={k:v for k,v in row.items() if k!='degradation_class'}
        self.assertNotIn('degradation_class',self.runner.participant_metadata(blind_row,'synthetic_simple','blind'))
        for track in ('blind_synthetic','blind_real'):
            with self.assertRaises(ValueError): self.runner.participant_metadata(row,track)
            blind=self.runner.participant_metadata({k:v for k,v in row.items() if k!='degradation_class'},track)
            self.assertNotIn('degradation_class',blind);self.assertNotIn('clean_path',blind)

    def test_runner_processes_opaque_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sf.write(root / 'opaque.wav', np.zeros((4410, 2), dtype=np.float32), 44100)
            manifest = root / 'input.jsonl'
            manifest.write_text(json.dumps({'id': 'opaque', 'degraded_path': 'opaque.wav', 'sample_rate': 44100, 'channels': 2, 'duration_seconds': 0.1, 'degradation_class': 'lowpass'}) + '\n')
            env = {**os.environ, 'OPENRESTORE_DATASET': 'synthetic_simple', 'OPENRESTORE_DEGRADATION_ACCESS': 'informed', 'OPENRESTORE_INPUT_MANIFEST': str(manifest),
                   'OPENRESTORE_INPUT_ROOT': str(root), 'OPENRESTORE_OUTPUT_ROOT': str(root / 'out'),
                   'OPENRESTORE_OUTPUT_MANIFEST': str(root / 'result.jsonl')}
            subprocess.run([sys.executable, str(TEMPLATE / 'run_inference.py')], env=env, check=True, capture_output=True, text=True)
            result = json.loads((root / 'result.jsonl').read_text())
            self.assertEqual(result['id'], 'opaque')
            self.assertTrue((root / result['restored_audio_path']).exists())
            env['OPENRESTORE_DATASET'] = 'blind_synthetic'
            env.pop('OPENRESTORE_DEGRADATION_ACCESS')
            rejected = subprocess.run([sys.executable, str(TEMPLATE / 'run_inference.py')], env=env, capture_output=True, text=True)
            self.assertNotEqual(rejected.returncode, 0)
