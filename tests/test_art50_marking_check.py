import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from art50_marking_check import InputError, check_plan_bytes
from art50_marking_check.cli import main

TODAY = '2026-12-01'
DUE = 'marking-due $.system.placed_on_market: [info] marking-due 2026-12-02 (1 days from --today)\n'


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(Path('samples/clean-image.json').read_text())

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(args), out, err)
        return code, out.getvalue(), err.getvalue()

    def sample(self, name, code, finding, today=TODAY):
        actual, out, err = self.run_cli('samples/' + name + '.json', '--today', today)
        self.assertEqual(actual, code, (name, out, err))
        self.assertEqual(err, '')
        self.assertIn(finding, out)
        return out

    def evaluate(self, plan=None, today=TODAY):
        return check_plan_bytes(json.dumps(self.plan if plan is None else plan).encode(), today)

    def test_clean_image_plan(self):
        self.assertEqual(self.run_cli('samples/clean-image.json', '--today', TODAY), (0, DUE, ''))

    def test_layers_missing_image_and_container_text(self):
        self.sample('fail-layers-missing', 1, 'layers-missing')
        out = self.plan['outputs'][0]; out['layers'] = []
        code, lines = self.evaluate(); self.assertEqual(code, 1); self.assertIn('layers-missing', lines[0]); self.assertNotIn('layers-insufficient', lines[0])
        out.update(kind='text', text_form='container', typical_tokens=None, layers=['watermark'])
        self.assertIn('layers-missing', self.evaluate()[1][0])

    def test_layers_insufficient_aux_only_and_closed_product(self):
        self.sample('fail-layers-insufficient', 1, 'layers-insufficient')
        self.plan['system']['closed_product'] = True
        out = self.plan['outputs'][0]; out['layers'] = ['fingerprint']
        self.assertIn('layers-insufficient', self.evaluate()[1][0])
        out.update(kind='text', text_form='free-form', typical_tokens=201, layers=['logging'])
        self.assertIn('layers-insufficient', self.evaluate()[1][0])

    def test_closed_product_single_layer_pass_and_empty_fail(self):
        self.sample('closed-product', 0, 'marking-due')
        self.plan['system']['closed_product'] = True
        self.plan['outputs'][0]['layers'] = ['signed-metadata']
        self.assertEqual(self.evaluate()[0], 0)
        self.plan['outputs'][0]['layers'] = []
        code, lines = self.evaluate(); self.assertEqual(code, 1); self.assertIn('layers-missing', lines[0])

    def test_free_form_text_199_200_201_boundaries(self):
        for n, code, finding in [(199, 0, 'very-short-text'), (200, 0, 'boundary-200'), (201, 1, 'layers-missing')]:
            self.sample('text-' + str(n), code, finding)
        out = self.plan['outputs'][0]
        for n in (200, 201):
            out.update(kind='text', text_form='free-form', typical_tokens=n, layers=['watermark'])
            code, lines = self.evaluate(); self.assertEqual(code, 0); self.assertFalse(any('boundary-200' in line for line in lines))

    def test_metadata_signing_and_time_available_exemption(self):
        self.sample('fail-metadata-unsigned', 1, 'metadata-unsigned')
        self.sample('fail-metadata-untimestamped', 1, 'metadata-untimestamped')
        meta = self.plan['outputs'][0]['metadata']; meta.update(signed=False, timestamped=False, time_available=True)
        code, lines = self.evaluate(); self.assertEqual(code, 1); self.assertIn('metadata-unsigned', lines[0]); self.assertIn('metadata-untimestamped', lines[1])
        meta.update(signed=True, time_available=False); self.assertEqual(self.evaluate()[0], 0)
        meta.update(signed=False, time_available=True); self.plan['outputs'][0]['layers'] = ['watermark']; self.plan['system']['closed_product'] = True
        self.assertEqual(self.evaluate()[0], 0)

    def test_detection_offered_as_empty_and_invalid(self):
        self.sample('fail-detection-offered-as', 1, 'invalid detection channel(s): portal')
        self.plan['detection']['offered_as'] = []
        code, lines = self.evaluate(); self.assertEqual(code, 1); self.assertIn('detection-offered-as', lines[0])

    def test_detection_uncovered_primary_layers(self):
        self.sample('fail-detection-uncovered', 1, 'detection-uncovered')
        self.plan['outputs'][0]['layers'] += ['fingerprint', 'logging']
        self.assertEqual(self.evaluate()[0], 0)

    def test_detection_result_unsigned_and_fields(self):
        self.sample('fail-detection-result-unsigned', 1, 'detection-result-unsigned')
        self.sample('fail-detection-result-fields', 1, 'detector_id, timestamp')
        self.plan['detection']['result_fields'].append('extra'); self.assertEqual(self.evaluate()[0], 0)

    def test_detection_fee_boundaries(self):
        self.sample('fee-conditional', 0, 'fee-conditional $.detection.free: [info]')
        self.sample('fail-fee-not-allowed', 1, 'fee-not-allowed')
        self.plan['system']['monthly_eu_users'] = None; self.plan['detection']['free'] = False
        code, lines = self.evaluate(); self.assertEqual(code, 1); self.assertIn('fee-not-allowed', lines[0])

    def test_placed_on_market_boundaries_and_zero_and_passed(self):
        self.sample('placed-2026-08-01', 0, '2026-12-02 (1 days')
        self.sample('placed-2026-08-02', 0, '2026-08-02 (passed)')
        self.sample('placed-2026-08-02', 0, '2026-08-02 (0 days', '2026-08-02')

    def test_interop_deadlines_and_boundaries(self):
        self.sample('fail-interop-missing', 1, 'interop-missing', '2027-02-02')
        self.assertNotIn('interop-missing', self.sample('fail-interop-missing', 0, 'marking-due', '2027-02-01'))
        self.sample('fail-interop-late', 1, 'interop-late')
        self.plan['interop']['date'] = '2027-02-02'; self.assertEqual(self.evaluate()[0], 0)

    def test_cli_help_and_missing_or_bad_options(self):
        for flag in ('-h', '--help'):
            code, out, err = self.run_cli(flag); self.assertEqual(code, 0); self.assertIn('Usage:', out); self.assertEqual(err, '')
        file = 'samples/clean-image.json'
        for args in [(file, '--today', TODAY), ('--today', TODAY, file), (file, '--today='+TODAY), ('--today='+TODAY, file)]:
            self.assertEqual(self.run_cli(*args), (0, DUE, ''))
        for args in [(), ('--today', TODAY), (file,), (file, '--today'), (file, '--today='), (file, '--today', TODAY, '--today', TODAY), (file, 'extra', '--today', TODAY), (file, '--verbose', '--today', TODAY), (file, '--tod='+TODAY), ('-h', file), (file, '--today', '2026-02-29'), ('samples/no-file.json', '--today', TODAY), ('samples', '--today', TODAY)]:
            code, out, err = self.run_cli(*args); self.assertEqual(code, 2, args); self.assertEqual(out, ''); self.assertEqual(len(err.splitlines()), 1)

    def test_exit2_raw_bytes_json_and_schema_fail_closed(self):
        for file in ('bad-missing-key', 'bad-date'):
            code, out, err = self.run_cli('samples/'+file+'.json', '--today', TODAY); self.assertEqual(code, 2); self.assertEqual(out, ''); self.assertEqual(len(err.splitlines()), 1)
        invalid = [b'\xff', b'\xef\xbb\xbf{}', b'\x00', b'{', b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}', b'{"x":' + b'9' * 5000 + b'}']
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(InputError): check_plan_bytes(raw, TODAY)
        mutations = [
            lambda p: p.update(extra=1), lambda p: p.update(outputs=[]),
            lambda p: p['system'].update(monthly_eu_users=True), lambda p: p['system'].update(monthly_eu_users=-1),
            lambda p: p['system'].update(placed_on_market='２０２６-01-01'), lambda p: p['system'].update(placed_on_market='2026-01-01\n'),
            lambda p: p['system'].update(id='abc\n'), lambda p: p['outputs'][0].update(text_form='container'),
            lambda p: p['outputs'][0].update(typical_tokens=1), lambda p: p['outputs'][0].update(kind='text'),
            lambda p: p['outputs'][0].update(kind='text', text_form='free-form', typical_tokens=None),
            lambda p: p['outputs'][0].update(kind='text', text_form='free-form', typical_tokens=True),
            lambda p: p['outputs'][0].update(layers=['unknown']), lambda p: p['outputs'][0].update(layers=['watermark','watermark']),
            lambda p: p['detection'].update(offered_as=['api','api']), lambda p: p['detection'].update(result_fields=['a','a']),
            lambda p: p['detection'].update(offered_as=['api\n']), lambda p: p['interop'].update(option='unknown'),
        ]
        for mutate in mutations:
            plan = copy.deepcopy(self.plan); mutate(plan)
            with self.subTest(plan=plan), self.assertRaises(InputError): self.evaluate(plan)

    def test_cli_subprocess_entrypoint(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'art50_marking_check', 'samples/clean-image.json', '--today', TODAY], capture_output=True, text=True, check=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, DUE, ''))


if __name__ == '__main__':
    unittest.main()
