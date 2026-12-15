import html, json, re, time
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

ME = 'Ziheng Wang'
file = Path('papers.json')
papers = {p['id']:p for p in json.loads(file.read_text('utf8'))} if file.exists() else {}

def get(url):
    for i in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent':'vintces.icu publication index (vintces@gmail.com)'}), timeout=20) as r:
                return r.read().decode()
        except OSError:
            if i == 2: raise
            time.sleep(4)

def clean(s): return ' '.join(html.unescape(s).split())
def key(s): return re.sub(r'\W+', '', s.casefold())

def update(id):
    hf = json.loads(get('https://huggingface.co/api/papers/'+id))
    if not any(a.get('status')=='claimed_verified' and (a.get('user') or {}).get('_id')=='697c4c8387f5985c0c406a10' and a['name']==ME for a in hf['authors']): return
    time.sleep(3.2)
    page = get('https://arxiv.org/abs/'+id)
    def meta(field): return [clean(x) for x in re.findall('name="citation_'+field+'" content="(.*?)"',page,re.S)]
    names = [' '.join(reversed(n.split(', ',1))) for n in meta('author')]
    if ME not in names: raise ValueError('Check authors: '+id)
    title = meta('title')[0]
    stamp = int(parsedate_to_datetime(re.findall(r'\[v\d+\]</strong>\s*([^<]+? UTC)',page)[-1]).timestamp()*1000)
    old = papers.get(id,{})
    p = dict(id=id,title=title,authors=names,date=meta('date')[0].replace('/','-'),updated=stamp)
    for k,field,prefix in [('code','githubRepo','https://github.com/'),('project','projectPage','https://')]:
        link = hf.get(field) or old.get(k,'')
        if link.startswith(prefix) and re.fullmatch(r'https://[\w./-]+',link): p[k]=link
    # Ignore mirrors, anonymous records and title collisions. Compare public revisions, not indexing times.
    try:
        results=json.loads(get('https://api2.openreview.net/notes/search?term='+quote('"'+title+'"')+'&source=all'))
        for n in results['notes']:
            def value(k): return n['content'].get(k,{}).get('value')
            if key(value('title') or '')!=key(title) or not value('authors'): continue
            if not value('venueid') or value('venueid').startswith('OpenReview.net/') or n['forum']!=n['id']: continue
            authors=[a['fullname'] if isinstance(a,dict) else a for a in value('authors')]
            if ME not in authors or len(set(names)&set(authors))<3: continue
            if not re.fullmatch(r'[\w-]+',n['id']): continue
            if (n.get('mdate') or 0)>p['updated']:
                p.update(review=n['id'],title=clean(value('title')),authors=authors,updated=n['mdate'])
    except (OSError,ValueError,KeyError,TypeError) as e: print('OpenReview unavailable:',e)
    if old.get('updated',0)<=p['updated']: papers[id]=p

index=get('https://huggingface.co/vintces/papers')
ids=set(re.findall(r'/papers/(\d{4}\.\d{4,5})\b',index))
if not ids: raise RuntimeError('No author records; retaining previous data')
for id in sorted(ids | set(papers)): update(id)
if not papers: raise RuntimeError('No verified papers')
rows=sorted(papers.values(),key=lambda x:x['date'],reverse=True)
file.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n','utf8')
lines=[]
for p in rows:
    title=re.sub(r'([\\`*_\[\]<>])',r'\\\1',p['title'])
    links={'arXiv':'https://arxiv.org/abs/'+p['id']}
    if 'review' in p: links={'OpenReview':'https://openreview.net/forum?id='+p['review'],**links}
    for k in ('project','code'):
        if k in p: links[k.title()]=p[k]
    lines.append('- **'+title+'**  \n  '+p['date'][:7]+' · '+' · '.join(f'[{k}]({v})' for k,v in links.items()))
readme=Path('README.md')
a,b=readme.read_text('utf8').split('<!-- papers -->'); b=b.split('<!-- /papers -->')[1]
readme.write_text(a+'<!-- papers -->\n'+'\n'.join(lines)+'\n<!-- /papers -->'+b,'utf8')
