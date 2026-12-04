import unittest
import json
from pathlib import Path
from jsonschema import Draft202012Validator
from openrestor.submissions.dataset_contract import build_inference_manifest, select_evaluation_rows, validate_submission

class DatasetContractTests(unittest.TestCase):
    def test_v2_schema_requires_dataset_and_partial_classes(self):
        schema = json.loads((Path(__file__).resolve().parents[1] / 'schemas/submission_manifest_v2.schema.json').read_text())
        validator = Draft202012Validator(schema)
        base = {'submission_id': 'example', 'image': 'local:test', 'inference_command': 'run'}
        self.assertTrue(validator.is_valid({**base, 'dataset': 'synthetic_simple', 'degradation_access': 'informed', 'coverage': 'partial', 'supported_classes': ['lowpass']}))
        self.assertFalse(validator.is_valid({**base, 'dataset': 'synthetic_simple', 'degradation_access': 'informed', 'coverage': 'partial'}))
        self.assertFalse(validator.is_valid({**base, 'dataset': 'synthetic_simple', 'coverage': 'full'}))
        self.assertTrue(validator.is_valid({**base, 'dataset': 'synthetic_simple', 'degradation_access': 'blind', 'coverage': 'full'}))
        self.assertFalse(validator.is_valid({**base, 'dataset': 'synthetic_simple', 'degradation_access': 'blind', 'coverage': 'partial', 'supported_classes': ['lowpass']}))
        self.assertFalse(validator.is_valid({**base, 'dataset': 'blind_real', 'coverage': 'full', 'supported_classes': ['lowpass']}))

    def test_partial_selection_excludes_other_classes(self):
        rows = [{'degradation_recipe_id': x} for x in ('lowpass', 'noise', 'clipping')]
        spec = {'dataset': 'synthetic_simple', 'degradation_access': 'informed', 'coverage': 'partial', 'supported_classes': ['lowpass', 'clipping']}
        self.assertEqual([x['degradation_recipe_id'] for x in select_evaluation_rows(rows, spec, ['lowpass', 'noise', 'clipping'])], ['lowpass', 'clipping'])
        with self.assertRaises(ValueError):
            select_evaluation_rows(rows[:1], spec, ['lowpass', 'noise', 'clipping'])

    def test_coverage_and_dataset_selection(self):
        available={'lowpass','clipping','noise'}
        validate_submission({'dataset':'synthetic_simple','degradation_access':'informed','coverage':'full'},available)
        validate_submission({'dataset':'synthetic_simple','degradation_access':'informed','coverage':'partial','supported_classes':['lowpass','clipping']},available)
        validate_submission({'dataset':'blind_synthetic','coverage':'full'},available)
        for bad in [
            {'dataset':'blind_real','coverage':'partial','supported_classes':['lowpass']},
            {'dataset':'blind_synthetic','coverage':'full','supported_classes':['lowpass']},
            {'dataset':'synthetic_simple','degradation_access':'informed','coverage':'partial','supported_classes':['lowpass','bad']},
            {'dataset':'synthetic_simple','degradation_access':'informed','coverage':'partial','supported_classes':['lowpass']*2},
            {'dataset':'synthetic_simple','degradation_access':'informed','coverage':'partial','supported_classes':list(available)},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError): validate_submission(bad,available)

    def test_private_manifest_strips_metadata_and_opaque_id(self):
        rows=[{'id':'real-source--lowpass','degraded_path':'secret/lowpass.wav','degradation_recipe_id':'lowpass',
               'sample_rate':44100,'channels':2,'duration_seconds':30,'clean_path':'private.wav',
               'degradation_chain':['lowpass'],'degradation_params':{'cutoff':3000}}]
        key=b'k'*32
        diagnostic,mapping=build_inference_manifest(rows,'synthetic_simple',key,['lowpass'],degradation_access='informed')
        blind,_=build_inference_manifest(rows,'blind_synthetic',key,['lowpass'])
        self.assertEqual(diagnostic[0]['degradation_class'],'lowpass')
        synthetic_blind,_=build_inference_manifest(rows,'synthetic_simple',key,['lowpass'],degradation_access='blind')
        self.assertNotIn('lowpass',str(synthetic_blind))
        with self.assertRaises(ValueError): build_inference_manifest(rows,'synthetic_simple',key,['lowpass'])
        with self.assertRaises(ValueError): validate_submission({'dataset':'synthetic_simple','coverage':'partial','degradation_access':'blind','supported_classes':['lowpass']}, {'lowpass','noise'})
        self.assertNotIn('lowpass',str(blind));self.assertNotIn('private',str(blind));self.assertNotIn('secret/',str(blind))
        self.assertEqual(mapping[0]['original_id'],rows[0]['id'])
        self.assertNotEqual(blind[0]['id'],diagnostic[0]['id'])
        self.assertEqual(blind,build_inference_manifest(rows,'blind_synthetic',key,['lowpass'])[0])
        self.assertNotEqual(blind,build_inference_manifest(rows,'blind_synthetic',b'z'*32,['lowpass'])[0])
        with self.assertRaises(ValueError): build_inference_manifest(rows,'synthetic_simple',key,['noise'],degradation_access='informed')
        with self.assertRaises(ValueError): build_inference_manifest(rows*2,'blind_real',key,[])
        with self.assertRaises(ValueError): build_inference_manifest(rows,'blind_real',b'short',[])
