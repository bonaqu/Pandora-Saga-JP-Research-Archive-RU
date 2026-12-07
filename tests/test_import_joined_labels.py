import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from bs4 import BeautifulSoup
from dom_translation import packet,apply,rebase_packet,joined_label_nodes,nodes,structure

class JoinedLabelsTests(unittest.TestCase):
    def fixture(self,root,kind='a',suffix=''):
        text='攻撃<br/>魔法'
        if kind=='a':text='<td><a href="#s">'+text+suffix+'</a></td>'
        elif kind=='td.sk1':text='<td class="sk1">'+text+suffix+'</td>'
        else:text='<td class="desc">'+text+'</td>'
        p=root/'src.html';p.write_text('<html><body><table><tr>'+text+'</tr></table></body></html>',encoding='utf-8');pack=packet(p)
        g={'ids':[0,1],'sources':['攻撃','魔法'],'ru':'Умение'}
        if kind!='a':g['container']='td.sk1'
        pack['entries'][0]['ru']='Умение';pack['entries'][1]['ru']='';pack['joinedLabels']=[g]
        return p,pack
    def test_exact_link_and_cell(self):
        for k in ('a','td.sk1'):
            with self.subTest(k=k),tempfile.TemporaryDirectory() as td:
                root=Path(td);p,pack=self.fixture(root,k);out=root/'ru.html';apply(p,pack,out)
                soup=BeautifulSoup(out.read_text(encoding='utf-8'),'html.parser');self.assertEqual(soup.find('td').get_text(),'Умение');self.assertEqual(len(soup.find_all('br')),1)
                self.assertEqual(structure(BeautifulSoup(p.read_text(encoding='utf-8'),'html.parser')),structure(soup));self.assertEqual(rebase_packet(pack,p)['joinedLabels'],pack['joinedLabels'])
    def test_marker_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);p,pack=self.fixture(r,suffix='<span class="color_redb">*</span>');out=r/'ru.html';apply(p,pack,out);s=BeautifulSoup(out.read_text(encoding='utf-8'),'html.parser');self.assertEqual(s.a['href'],'#s');self.assertEqual(s.a.get_text(),'Умение*')
    def test_reject_ordinary_cell_and_unmarked_skill_cell(self):
        for k in ('ordinary','td.sk1'):
            with self.subTest(k=k),tempfile.TemporaryDirectory() as td:
                r=Path(td);p,pack=self.fixture(r,k)
                if k=='td.sk1':pack['joinedLabels'][0].pop('container')
                with self.assertRaises(ValueError):apply(p,pack,r/'ru.html')
    def test_reject_duplicate_and_unbound_empty(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);p,pack=self.fixture(r)
            for k in ('duplicate','unbound','wrongSource','wrongRu','wrongIds','wrongShape'):
                with self.subTest(k=k):
                    trial=copy.deepcopy(pack)
                    if k=='duplicate':trial['joinedLabels']*=2
                    if k=='unbound':trial.pop('joinedLabels')
                    if k=='wrongSource':trial['joinedLabels'][0]['sources'][1]='別'
                    if k=='wrongRu':trial['entries'][1]['ru']='Непусто'
                    if k=='wrongIds':trial['joinedLabels'][0]['ids']=[1,0]
                    if k=='wrongShape':trial['joinedLabels']=[{}]
                    with self.assertRaises(ValueError):apply(p,trial,r/'ru.html')
                    with self.assertRaises(ValueError):rebase_packet(trial,p)
    def test_reject_nested_or_extra_text(self):
        for suffix in ('<span>*</span>','<span class="color_redb"><b>*</b></span>','<em>another label</em>','another label'):
            with self.subTest(suffix=suffix),tempfile.TemporaryDirectory() as td:
                r=Path(td);p,pack=self.fixture(r,suffix=suffix)
                with self.assertRaises(ValueError):apply(p,pack,r/'ru.html')
if __name__=='__main__':unittest.main()
