import unittest
import tempfile
from photopair import *

def sample():
    a=np.full((H,W,3),(233,239,236),np.uint8)
    rng=np.random.default_rng(42)
    for x,y,r in rng.integers([85,95,4],[815,985,28],(180,3)):
        cv.circle(a,(int(x),int(y)),int(r),(19,int(x%130+65),125),-1)
    cv.rectangle(a,(270,470),(630,610),(15,44,55),-1)
    cv.putText(a,'DEMO',(315,568),cv.FONT_HERSHEY_SIMPLEX,2.7,(255,255,255),5)
    m=cv.getRotationMatrix2D((450,540),8,.91)
    b=cv.warpAffine(a,m,(W,H),borderValue=(233,239,236))
    return Image.fromarray(a),Image.fromarray(b),m

class Tests(unittest.TestCase):
    def test_auto(self):
        a,b,m=sample()
        r=auto(a,b)
        np.testing.assert_allclose(r@np.vstack([m,[0,0,1]]),np.eye(2,3),atol=1.5)
        self.assertLess(np.mean(np.abs(np.asarray(a,float)-np.asarray(render(b,r,[]),float))),3)
    def test_blank(self):
        a=Image.new('RGB',(W,H))
        with self.assertRaises(ValueError):auto(a,a)
    def test_points(self):
        p=np.array([[100,180],[540,470]])
        q=np.array([[170,150],[620,310]])
        np.testing.assert_allclose(np.c_[p,[1,1]]@matrix(p,q).T,q)
        with self.assertRaises(ValueError):matrix(p,p[::-1])
    def test_privacy(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'original.jpg'
            exif=Image.Exif()
            exif[270]='TEST ID'
            Image.new('RGB',(200,200),'red').save(f,exif=exif)
            a=read_photo(f)
            b=render(a,None,[(350,440,550,640)])
            out=collage([b,b])
            dest=Path(d)/'out.png'
            out.save(dest)
            with Image.open(dest) as check:
                self.assertFalse(check.getexif())
                self.assertEqual(check.getpixel((450,612)),(16,18,21))
                self.assertEqual(check.size,(1812,1152))
            self.assertEqual(collage([a,b],True).size,(900,2316))
            self.assertIn(b'TEST ID',f.read_bytes())
    def test_verified_export(self):
        im=Image.new('RGBA',(13,17),(1,2,3,255))
        im.info['exif']=b'patient identifier'
        im.info['comment']='private'
        with Image.open(BytesIO(verified_png(im))) as result:
            self.assertEqual(result.info,{})
            self.assertEqual(result.mode,'RGB')
            self.assertEqual(result.getpixel((5,5)),(1,2,3))
    def test_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            dest=Path(folder)/'a.png'
            dest.write_bytes(b'original')
            with self.assertRaises(FileExistsError):save_new(dest,Image.new('RGB',(10,10)))
            self.assertEqual(dest.read_bytes(),b'original')
    def test_vertical_masks(self):
        im=Image.new('RGB',(W,H),'white')
        pair=[render(im,None,[(10,10,60,60)]) for _ in range(2)]
        with Image.open(BytesIO(verified_png(collage(pair,True)))) as result:
            for y in (92,H+84+92):
                self.assertEqual(result.getpixel((20,y)),(16,18,21))
    def test_detector(self):
        self.assertFalse(cv.CascadeClassifier(cv.data.haarcascades+'haarcascade_frontalface_default.xml').empty())

if __name__=='__main__':unittest.main()

