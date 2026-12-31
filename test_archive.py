import tempfile
import unittest
from unittest.mock import patch
from archive import *

class DuplicateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.a=self.root/'a'/'image.bmp'
        self.b=self.root/'b'/'image.bmp'
        for path in (self.a,self.b):
            path.parent.mkdir()
            Image.new('RGB',(100,100),'red').save(path)

    def pair(self):
        a,b=[read(path,self.root) for path in (self.a,self.b)]
        classify([a,b])
        return a,b

    def test_distinct_same_name_same_size(self):
        Image.new('RGB',(100,100),'blue').save(self.b)
        a,b=self.pair()
        self.assertEqual(a.size,b.size)
        self.assertEqual(a.path.name,b.path.name)
        self.assertIs(b.conflict,a)
        self.assertIsNone(b.exact)
        with self.assertRaises(ValueError):relocate(self.root,b)
        self.assertTrue(self.b.exists())

    def test_same_hash_not_enough(self):
        Image.new('RGB',(100,100),'green').save(self.b)
        with patch('archive.digest',return_value='identical-test-value'):
            a,b=self.pair()
        self.assertIsNone(b.exact)
        self.assertIs(b.conflict,a)

    def test_changed_since_scan(self):
        a,b=self.pair()
        Image.new('RGB',(100,100),'green').save(self.a)
        with self.assertRaises(ValueError):relocate(self.root,b)
        self.assertTrue(self.b.exists())

    def test_rename_restore(self):
        self.b=self.b.rename(self.b.with_name('renamed.bmp'))
        a,b=self.pair()
        self.assertIs(b.exact,a)
        relocate(self.root,b)
        self.assertEqual(list(paths(self.root,[])),[self.a])
        self.assertFalse(self.b.exists())
        relocate(self.root,b,True)
        self.assertTrue(equal(self.a,self.b))

    def test_restore_no_overwrite(self):
        a,b=self.pair()
        relocate(self.root,b)
        self.b.write_bytes(b'new')
        with self.assertRaises(FileExistsError):relocate(self.root,b,True)
        self.assertEqual(self.b.read_bytes(),b'new')

    def test_jpeg_variant(self):
        sample=Image.open(Path(__file__).with_name('demo-before.png'))
        sample.save(self.a)
        self.b=self.b.with_suffix('.jpg')
        sample.save(self.b,quality=85)
        sample.close()
        a,b=self.pair()
        self.assertIsNone(b.exact)
        self.assertIs(b.near,a)

    def test_categories(self):
        for i,n in enumerate(['грудь','живот','блефара','фейслифтинг','отопластика','ринопластика']):
            self.assertEqual(category(n+'/1.jpg'),CATS[i])
        self.assertEqual(category('живот/грудь/1.jpg'),UNKNOWN)

    def test_tags_separate_and_local(self):
        with patch.dict(os.environ,LOCALAPPDATA=str(self.root/'local')):
            db=catalog()
            with db:db.execute('INSERT INTO tags VALUES (?,?,?,?,?)',(str(self.a),digest(self.a),CATS[0],'A12',STAGES[1]))
            db.close()
            events=queue.Queue()
            scan(self.root,events,threading.Event())
            a,b=list(events.queue)[-1][1][0]
            self.assertEqual(a.patient,'A12')
            self.assertEqual(b.patient,'')
            self.assertIs(b.exact,a)

    def test_visual_suggestion_requires_two_examples(self):
        a,b=self.pair()
        b.sha='distinct-example'
        for p in (a,b):
            p.cat=CATS[0]
            p.manual=True
            p.features=np.array([1.,0.])
        c=Photo(self.root/'test',1,'other',0,(),UNKNOWN,features=np.array([.94,.1]))
        suggest([a,c])
        self.assertEqual(c.cat,UNKNOWN)
        suggest([a,b,c])
        self.assertEqual(c.cat,CATS[0])
        self.assertFalse(c.manual)
        b.cat=CATS[1]
        c.cat=UNKNOWN
        suggest([a,b,c])
        self.assertEqual(c.cat,UNKNOWN)

    def test_hard_link_cannot_move(self):
        self.b.unlink()
        os.link(self.a,self.b)
        a,b=self.pair()
        with self.assertRaises(ValueError):relocate(self.root,b)
        self.assertTrue(self.b.exists())
