import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from deploy import guidebooks as g


class Guidebooks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx=patch.object(g,'CACHE',Path(tmp.name))
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_recruitment_and_guide_are_separate(self):
        body='📖 𝐆𝐮𝐢𝐝𝐞𝐛𝐨𝐨𝐤: [bit.ly/abc]\nPendaftaran: https://bit.ly/def\nhttps://bit.ly/GuidebookToba'
        self.assertEqual(list(g.candidates(body)),['https://bit.ly/abc','https://bit.ly/GuidebookToba'])
        self.assertEqual(list(g.candidates('Guidebook https://bit.ly/formABC')),[])

    def test_explicit_guide_format_berkas_is_not_application_form(self):
        self.assertEqual(list(g.candidates('Tautan Guidebook\nhttps://bit.ly/FormatBerkasRekrutmenTimContoh\nTautan Pendaftaran\nhttps://bit.ly/RekrutmenTerbukaTimContoh')),['https://bit.ly/FormatBerkasRekrutmenTimContoh'])
        self.assertEqual(list(g.candidates('Pendaftaran https://bit.ly/FormatBerkasRekrutmenTimContoh')),[])

    def test_no_nonpublic_address(self):
        for u in ['http://bit.ly/a','https://bit.ly.bad.com/a','https://127.0.0.1/f.pdf',
                  'https://drive.google.com@127.0.0.1/file/','https://bit.ly:443/a','https://bit.ly/a\n']:
            with self.assertRaises(g.Reject):
                g.checked(u)
        with patch.object(g.socket,'getaddrinfo',return_value=[(None,None,None,None,('169.254.169.254',443))]):
            with self.assertRaises(g.Reject):
                g.pinned('bit.ly')

    def test_deny_redirect(self):
        with patch.object(g,'request',return_value='https://internal/metadata') as fetch:
            with self.assertRaises(g.Reject):
                g.fetch('https://bit.ly/Guidebook',{},[])
            self.assertEqual(fetch.call_count,1)

    def test_folder_only_guide(self):
        def row(name,id):
            return f'<tr data-id="{id*20}"><div aria-label="{name} PDF Shared"></div></tr>'
        normal=row('Guidebook 2027','a')+row('CV','b')+row('Formulir','c')
        self.assertIn('a'*20,g.folder_target(normal))
        for bad in [normal+row('Panduan','d'),row('Guidebook surat komitmen','e'),'']:
            with self.assertRaises(g.Reject):
                g.folder_target(bad)

    def test_folder_redirect(self):
        folder='https://drive.google.com/drive/folders/'+'a'*18
        with patch.object(g,'request',side_effect=[folder, 'https://accounts.google.com/']) as req:
            with self.assertRaises(g.Reject):
                g.fetch(folder+'/',{},[])
            self.assertEqual(req.call_count,2)

    def test_mobile_folder_url_is_canonicalized(self):
        from unittest.mock import patch
        mobile='https://drive.google.com/drive/u/0/mobile/folders/'+'a'*22
        canonical='https://drive.google.com/drive/folders/'+'a'*22
        seen=[]
        def fake(url,file=None):
            seen.append(url)
            if url==canonical:
                file.write_text('<tr data-id="'+('b'*22)+'"><span aria-label="Guidebook PDF"></span></tr>')
                return None
            if "drive.usercontent" in url:
                file.write_bytes(b"%PDF-1.4\n"+b"x"*100+b"%%EOF");return None
            raise AssertionError(url)
        with patch.object(g,'request',fake):
            g.fetch(mobile,{},[])
        self.assertEqual(seen[0],canonical)

    def test_not_a_pdf(self):
        def fake(url,file):
            file.write_bytes(b'<html>'+b'X'*200)
        with patch.object(g,'request',fake):
            with self.assertRaises(g.Reject):
                g.fetch('https://drive.google.com/file/d/ABCDEFGHIJKabcdef/view',{},[])
        self.assertEqual(list(g.CACHE.iterdir()),[])

    def test_content_dedup(self):
        data=b'%PDF-1.4\n'+b'x'*100+b'%%EOF'
        def fake(url,file): file.write_bytes(data)
        with patch.object(g,'request',fake):
            for letter in 'ab':
                name=g.fetch('https://drive.google.com/file/d/'+letter*22+'/view',{},[])
                self.assertEqual(name,g.sha(data)+'.pdf')
        self.assertEqual(len(list(g.CACHE.glob('*.pdf'))),1)

    def test_evidence_cites_page_and_no_contacts(self):
        rows=g.extract('Hubungi Divisi Humas 08122222222\nDivisi Humas tim@x.id\fTerbuka untuk seluruh program studi\nPendaftaran 29 Desember 2026')
        self.assertEqual([row['topic'] for row in rows],['Prodi','Jadwal'])
        self.assertTrue(all(row['page']==2 for row in rows))

    def test_retry_idempotent(self):
        url='https://bit.ly/Guidebook'
        with patch.object(g,'fetch',side_effect=g.Reject('http-429')) as fn:
            ledger={}
            for _ in range(2):g.backfill([url],ledger,1,time.monotonic()+10)
            self.assertEqual(fn.call_count,1)
            self.assertEqual(ledger[url]['reason'],'http-429')

    def test_published_fields_only(self):
        url='https://bit.ly/a'
        g.publish({'id':[url]},{url:{'trail':['secret'],'file':'book','time':2}},
                  {'book':{'evidence':[{'topic':'Prodi','page':1,'text':'Prodi'}]}})
        obj=g.read(g.CACHE/'index.json')
        self.assertEqual(obj['id']['status'],'analyzed')
        self.assertNotIn('secret',str(obj))
        self.assertNotIn('file',obj['id'])

if __name__=='__main__':
    unittest.main()
