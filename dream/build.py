"""把本地实验、模型样本与绘图脚本合成无需服务器的 HTML。"""
import json
from pathlib import Path
base=Path(__file__).resolve().parent

def read(name):
    return (base/name).read_text(encoding='utf-8-sig')

def pack():
    db=json.loads(read('experiment.json'))
    dreams=json.loads(read('dreams.json'))
    assert dreams
    ids={n['id'] for n in db['nodes'] if n['initial'] >= db['threshold']}
    for d in dreams:
        assert len(set(d['ids']))==3 and set(d['ids'])<=ids
        assert any(a in d['ids'] and b in d['ids'] for a,b in db['edges'])
        assert d['text'] and d['prompt'] and d['seed'] is not None and d['model']
    html=read('index.html').replace('/*STYLES*/',read('lab.css'))
    for tag,obj in [('DATA',db),('DREAMS',dreams)]:
        html=html.replace('/*'+tag+'*/',json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))
    html=html.replace('/*JS*/','\n'.join(map(read,['whale.js','ocean.js','memory.js','app.js'])))
    destination=base.parent/'docs'/'index.html'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(html,encoding='utf-8',newline='\n')
    print(len(dreams),'dreams and',len(db['nodes']),'memory records bundled.')

if __name__=='__main__':
    pack()