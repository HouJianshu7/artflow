import io
import unittest
from PIL import Image
from image_checks import inspect_image

class ImageChecks(unittest.TestCase):
    def png(self):
        buf=io.BytesIO()
        Image.new('RGBA',(32,16),(1,2,3,0)).save(buf,format='PNG')
        return buf.getvalue()
    def test_correct_attributes(self):
        self.assertEqual(inspect_image(self.png(),'a.png',{'width':32,'alpha':'required'})['status'],'pass')
    def test_mismatch(self):
        r=inspect_image(self.png(),'a.jpg',{'width':100,'max_bytes':1,'alpha':'forbidden'})
        self.assertEqual(len(r['issues']),4)
    def test_invalid(self):
        self.assertEqual(inspect_image(b'bad','a.png',{})['status'],'invalid')
    def test_bad_spec(self):
        with self.assertRaises(ValueError):
            inspect_image(self.png(),'a.png',{'width':-1})
