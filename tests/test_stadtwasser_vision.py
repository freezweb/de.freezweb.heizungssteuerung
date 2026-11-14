"""Run in the vision venv: python test_stadtwasser_vision.py <module-path>."""
import copy
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE = Path(sys.argv[1]) if __name__ == '__main__' and len(sys.argv) > 1 else Path(__file__).parents[1] / 'tools/stadtwasser_vision.py'
spec = importlib.util.spec_from_file_location('stadtwasser_under_test', MODULE)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
try:
    spec.loader.exec_module(m)
except ModuleNotFoundError as exc:
    if exc.name.split('.')[0] in {'cv2', 'numpy', 'paho', 'tflite_runtime'}:
        raise unittest.SkipTest('Requires the dedicated Stadtwasser vision environment') from exc
    raise


class VisionTests(unittest.TestCase):
    def setUp(self):
        self.image = m.np.zeros((480, 640, 3), dtype=m.np.uint8)
        self.recognizer = m.MeterRecognizer.__new__(m.MeterRecognizer)
        self.recognizer.registration_reference = m.np.zeros((480, 640), dtype=m.np.uint8)
        self.recognizer.registration_mask = m.np.ones((480, 640), dtype=m.np.uint8)
        self.now = 1791513600.0
        self.state = {'validated_m3':73.7877, 'last_good_epoch':self.now-4*86400,
                      'last_value_epoch':self.now-4*86400, 'last_candidate_m3':73.7877,
                      'last_candidate_epoch':self.now-4*86400, 'recent_candidates':[73.7877]*3,
                      'resync_candidates':[], 'flow_l_min':1.6}

    def reading(self, value=75.5107, confidence=.91):
        return m.Reading(value,str(value),confidence,[],[],[])

    def alignment(self, score=.991, x=-2.2, y=-26.5, angle=0):
        a=m.math.radians(angle)
        warp=m.np.array([[m.math.cos(a),-m.math.sin(a),x],[m.math.sin(a),m.math.cos(a),y]],dtype=m.np.float32)
        with patch.object(m.cv2,'findTransformECC',return_value=(score,warp)):
            return self.recognizer.register_camera_image(self.image)

    def test_observed_displacement_is_aligned(self):
        self.assertEqual(self.alignment().shape,self.image.shape)

    def test_excess_displacement_is_rejected(self):
        with self.assertRaises(ValueError):self.alignment(y=-33)

    def test_weak_alignment_is_rejected(self):
        with self.assertRaises(ValueError):self.alignment(score=.84)

    def test_excess_rotation_is_rejected(self):
        with self.assertRaises(ValueError):self.alignment(angle=4)

    def test_nan_alignment_is_rejected(self):
        with self.assertRaises(ValueError):self.alignment(score=float('nan'))

    def test_failed_alignment_does_not_read_unaligned_rois(self):
        with patch.object(m.cv2,'findTransformECC',side_effect=m.cv2.error('test')):
            with self.assertRaises(ValueError):self.recognizer.register_camera_image(self.image)

    def test_low_confidence_does_not_advance(self):
        self.assertFalse(m.validate_reading(self.state,self.reading(confidence=.3),self.now)[0])
        self.assertEqual(self.state['validated_m3'],73.7877)

    def test_negative_reading_does_not_advance(self):
        self.assertFalse(m.validate_reading(self.state,self.reading(73),self.now)[0])
        self.assertEqual(self.state['validated_m3'],73.7877)

    def test_large_ocr_error_never_resyncs(self):
        for i in range(15):
            self.assertFalse(m.validate_reading(self.state,self.reading(33323),self.now+i*10)[0])
        self.assertEqual(self.state['validated_m3'],73.7877)

    def test_twelve_consistent_images_needed_after_outage(self):
        for i in range(11):
            self.assertFalse(m.validate_reading(self.state,self.reading(),self.now+i*10)[0])
            self.assertEqual(self.state['validated_m3'],73.7877)
        self.assertTrue(m.validate_reading(self.state,self.reading(),self.now+110)[0])
        self.assertEqual(self.state['validated_m3'],75.5107)
        self.assertEqual(self.state['flow_l_min'],0)

    def test_recent_large_jump_still_blocked(self):
        self.state['last_good_epoch']=self.now-60
        self.assertFalse(m.validate_reading(self.state,self.reading(),self.now)[0])

    def normal_state(self):
        return {'validated_m3':79.5233, 'last_good_epoch':self.now-1000,
                'last_value_epoch':self.now-1000, 'last_candidate_m3':79.5233,
                'last_candidate_epoch':self.now-1000, 'recent_candidates':[79.5233]*3}

    def test_three_consecutive_images_confirm(self):
        state=self.normal_state()
        for i in range(2):
            self.assertFalse(m.validate_reading(state,self.reading(79.5243),self.now+i*10)[0])
            self.assertEqual(state['last_good_epoch'],self.now-1000)
            self.assertEqual(state['validated_m3'],79.5233)
        self.assertTrue(m.validate_reading(state,self.reading(79.5243),self.now+20)[0])
        self.assertEqual(state['validated_m3'],79.5243)

    def test_rejected_images_break_confirmation(self):
        state=self.normal_state()
        for i in range(12):
            value=79.5293 if i%2==0 else 79.4233
            self.assertFalse(m.validate_reading(state,self.reading(value),self.now+i*10)[0])
        self.assertEqual(state['validated_m3'],79.5233)
        self.assertEqual(state['last_good_epoch'],self.now-1000)

    def test_low_confidence_breaks_confirmation(self):
        state=self.normal_state()
        for i in range(12):
            confidence=.91 if i%3<2 else .1
            self.assertFalse(m.validate_reading(state,self.reading(79.5293,confidence),self.now+i*10)[0])
        self.assertEqual(state['validated_m3'],79.5233)

    def test_widely_spaced_images_do_not_refresh_or_advance(self):
        state=self.normal_state()
        for i in range(4):
            self.assertFalse(m.validate_reading(state,self.reading(79.5293),self.now+i*300)[0])
        self.assertEqual(state['validated_m3'],79.5233)
        self.assertEqual(state['last_good_epoch'],self.now-1000)

    def test_restart_does_not_reuse_unconfirmed_history(self):
        state=self.normal_state()
        state['recent_candidates']=[79.5293]*3
        self.assertFalse(m.validate_reading(state,self.reading(79.5293),self.now)[0])
        self.assertEqual(state['validated_m3'],79.5233)

    def test_negative_majority_blocks_positive_resync_outliers(self):
        state=self.normal_state()
        state['last_good_epoch']=self.now-3600
        for i in range(60):
            value=79.6233 if i%4==0 else 79.4233
            self.assertFalse(m.validate_reading(state,self.reading(value),self.now+i*10)[0])
        self.assertEqual(state['validated_m3'],79.5233)

    def test_nonfinite_results_never_refresh(self):
        for value,confidence in [(float('nan'),.9),(float('inf'),.9),(79.5243,float('nan'))]:
            state=self.normal_state()
            self.assertFalse(m.validate_reading(state,self.reading(value,confidence),self.now)[0])
            self.assertEqual(state['last_good_epoch'],self.now-1000)

    def test_archive_is_bounded_and_preserves_original_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(m,'DEBUG_DIR',Path(folder)), patch.object(m,'EVIDENCE_MAX_RECORDS',2):
                state=self.normal_state()
                before=copy.deepcopy(state)
                for i in range(3):
                    m.preserve_evidence(bytes([i]),self.reading(),state,False,'test',self.now+i)
                images=sorted((Path(folder)/'archive').glob('*.jpg'))
                self.assertEqual([p.read_bytes() for p in images],[b'\x01',b'\x02'])
                self.assertEqual(len(list((Path(folder)/'archive').glob('*.json'))),2)
                self.assertEqual(state,before)

    def test_discovery_flow_has_freshness_and_correct_class(self):
        d=m.discovery_payloads()['homeassistant/sensor/stadtwasser_vm_durchfluss/config']
        self.assertEqual(d['device_class'],'volume_flow_rate')
        self.assertEqual(d['availability_mode'],'all')
        self.assertEqual(len(d['availability']),2)
        self.assertIn('stale',d['availability'][1]['value_template'])

    def test_counter_preserves_history_and_exposes_measurement_age(self):
        d=m.discovery_payloads()['homeassistant/sensor/stadtwasser_vm_zaehlerstand/config']
        self.assertEqual(d['state_class'],'total_increasing')
        self.assertIn('last_valid_measurement',d['json_attributes_template'])
        self.assertIn('measurement_stale',d['json_attributes_template'])


if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]],verbosity=2)
