from pathlib import Path
from platform_data import ScenarioStore
from memorynet.associative import AssociativeMemory

def main():
    path=Path(__file__).resolve().parent/'artifacts'/'network.sqlite3'
    if not path.exists(): raise FileNotFoundError(path)
    s=ScenarioStore(path)
    try:
        s.db.execute('PRAGMA busy_timeout=30000')
        a=AssociativeMemory(s)
        while True:
            z=a.index(batch_size=64,max_memories=192)
            c=s.db.execute("select count(*) from cue_index where model=?",(a.model_key,)).fetchone()[0]
            print(c,flush=True)
            if not z['memories_indexed']:break
    finally:
        s.close()

if __name__=='__main__':main()