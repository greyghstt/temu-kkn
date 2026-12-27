import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from deploy import guidebooks as g


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx=patch.object(g,'CACHE',Path(tmp.name))
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_docs_export_not_forms(self):
        doc='https://docs.google.com/document/d/'+'a'*20+'/edit?usp=sharing'
        self.assertEqual(g.direct(g.checked(doc)),
                         'https://docs.google.com/document/d/'+'a'*20+'/export?format=pdf')
        for bad in ['https://docs.google.com/forms/d/e/'+'a'*20+'/viewform',
                    'https://docs.google.com/spreadsheets/d/'+'a'*20+'/edit']:
            with self.assertRaises(g.Reject):
                g.direct(g.checked(bad))
        body='Guidebook: '+doc+'\nPendaftaran: https://docs.google.com/forms/d/e/'+'b'*20+'/viewform'
        self.assertEqual(list(g.candidates(body)),[doc])

    def test_drive_u0_file(self):
        url='https://drive.google.com/drive/u/0/file/d/'+'a'*20+'/view'
        self.assertEqual(g.direct(g.checked(url)),
                         'https://drive.usercontent.google.com/download?id='+'a'*20+'&export=download')
        self.assertEqual(list(g.candidates('Guidebook '+url)),[url])

    def test_size_guard_and_quota(self):
        self.assertEqual(g.MAX_BYTES,150*1024**2)
        self.assertEqual(g.MAX_CACHE,8*1024**3)
        seen={}
        def run(args,**kw):
            seen['args']=args
            return type('P',(),{'returncode':0,'stdout':b'200\n'})()
        with patch.object(g,'pinned',return_value='drive.google.com:443:142.250.0.1'), \
             patch.object(g.subprocess,'run',run):
            self.assertIsNone(g.request('https://drive.google.com/file/d/'+'a'*20+'/view'))
        self.assertIn('--fsize='+str(g.MAX_BYTES),seen['args'])
        self.assertIn('--max-filesize',seen['args'])
        self.assertIn('--resolve',seen['args'])

    def test_accounts_redirect_is_access_required(self):
        url='https://drive.google.com/file/d/'+'a'*20+'/view'
        with patch.object(g,'request',return_value='https://accounts.google.com/ServiceLogin'):
            with self.assertRaisesRegex(g.Reject,'access-required'):
                g.fetch(url,{},[])
        folder='https://drive.google.com/drive/folders/'+'a'*18
        with patch.object(g,'request',return_value='https://accounts.google.com/'):
            with self.assertRaisesRegex(g.Reject,'access-required'):
                g.fetch(folder,{},[])

    def test_allowlist_and_pinning_intact(self):
        with self.assertRaises(g.Reject):
            g.checked('https://evil.example/x.pdf')
        with patch.object(g.socket,'getaddrinfo',return_value=[(None,None,None,None,('10.0.0.1',443))]):
            with self.assertRaises(g.Reject):
                g.pinned('drive.google.com')

    def test_truncated_punctuation_safe(self):
        long='Program studi ELINS terbuka untuk mahasiswa aktif, '*5
        rows=g.extract(long)
        self.assertEqual(len(rows),1)
        text=rows[0]['text']
        self.assertLessEqual(len(text),144)
        self.assertFalse(text.endswith((' ',',',';',':','-','/')))
        self.assertNotIn('  ',text)
        self.assertEqual(g.extract('Program studi ELINS '+('x'*150)+' 081234567890'),[])


if __name__=='__main__':
    unittest.main()

class SubFolder(unittest.TestCase):
    def test_only_labeled_folder(self):
        row='<tr data-id="'+'a'*22+'"><div aria-label="Guidebook Shared folder"></div></tr>'
        self.assertTrue(g.folder_target(row).endswith('a'*22))
        with self.assertRaises(g.Reject):
            g.folder_target(row.replace("Guidebook","CV"))
    def test_no_implicit_first_version(self):
        raw=''.join('<tr data-id="'+c*22+'"><div aria-label="Guidebook PDF Shared"></div></tr>' for c in 'ab')
        with self.assertRaises(g.MultipleGuides) as ex:
            g.folder_target(raw)
        self.assertEqual(len(ex.exception.urls),2)
