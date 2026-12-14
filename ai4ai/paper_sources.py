"""Bounded public scholarly retrieval. Text is data, never executable instructions."""
import hashlib,json,re,time,urllib.parse,urllib.request
from html.parser import HTMLParser
from datetime import datetime,timezone

ID=re.compile(r'\d{4}\.\d{4,5}(?:v[1-9]\d*)?')
HOSTS={'huggingface.co','arxiv.org','export.arxiv.org','ar5iv.labs.arxiv.org'}

def paper_id(value):
    if not isinstance(value,str) or not ID.fullmatch(value) or not 1<=int(value[2:4])<=12:raise ValueError('Use a canonical modern arXiv ID, optionally with vN')
    return value

def checked_url(url):
    parsed=urllib.parse.urlsplit(url)
    if parsed.scheme!='https' or parsed.hostname not in HOSTS or parsed.port not in {None,443} or parsed.username or parsed.password:raise ValueError('Only fixed HTTPS scholarly hosts are allowed')
    return url

class ScholarlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        checked_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url,deadline,max_bytes=6*1024*1024):
    checked_url(url);remaining=deadline-time.monotonic()
    if remaining<=0:raise TimeoutError('Literature retrieval budget exhausted')
    request=urllib.request.Request(url,headers={'User-Agent':'AI4AI-Literature/0.8 (+public research retrieval)','Accept':'application/json,text/markdown,text/html,text/plain'})
    with urllib.request.build_opener(ScholarlyRedirect()).open(request,timeout=min(15,remaining)) as response:
        checked_url(response.url);data=response.read(max_bytes+1)
        if len(data)>max_bytes:raise ValueError('Source exceeds the bounded retrieval size')
        return data.decode('utf-8','replace'),response.headers.get('Content-Type',''),response.url

class PaperHTML(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in {'script','style','head','nav','svg'}:self.skip+=1
        if self.skip:return
        if re.fullmatch('h[1-6]',tag):self.parts.append('\n'+'#'*int(tag[1])+' ')
        elif tag in {'p','div','section','article','tr','li','br'}:self.parts.append('\n')
        elif tag in {'td','th'}:self.parts.append(' | ')
    def handle_endtag(self,tag):
        if tag in {'script','style','head','nav','svg'} and self.skip:self.skip-=1
        elif not self.skip and tag in {'p','div','section','article','tr','li','h1','h2','h3','h4','h5','h6'}:self.parts.append('\n')
    def handle_data(self,text):
        if not self.skip:self.parts.append(text)

def normalize_text(value):
    return '\n'.join(re.sub(r'[ \t\r\f\v]+',' ',line).strip() for line in value.splitlines()).strip()

def sections(text):
    starts=[(m.start(),m.group(2).strip(),len(m.group(1))) for m in re.finditer(r'^(#{1,6})\s+(.+)$',text,re.M)]
    if not starts:starts=[(0,'Document',0)]
    elif starts[0][0]>0:starts.insert(0,(0,'Opening',0))
    result=[]
    for i,(at,title,level) in enumerate(starts[:160]):
        # A chapter includes its subsections; selecting Experimental Setup must
        # return its content rather than only the heading above Models/Data.
        end=next((position for position,_,depth in starts[i+1:] if not level or depth<=level),len(text))
        result.append({'index':i,'title':title[:180],'start':at,'end':end})
    return result

def is_full_text(text):
    # Availability check only; this never claims the Agent read the whole paper.
    headings=' '.join(s['title'] for s in sections(text)).lower()
    return len(text)>=6000 and bool(re.search(r'method|approach|framework|algorithm',headings)) and bool(re.search(r'experiment|evaluation|results',headings))

def metadata(item):
    value=item.get('paper',item);identity=paper_id(value['id'])
    return {'paper_id':identity,'title':str(value.get('title',identity))[:500],'authors':[str(a.get('name',''))[:100] if isinstance(a,dict) else str(a)[:100] for a in value.get('authors',[])[:30]],'published_at':value.get('publishedAt') or value.get('published_at'),'abstract':str(value.get('summary',''))[:12000],'url':'https://arxiv.org/abs/'+identity}

def search(query,limit,deadline):
    url='https://huggingface.co/api/papers/search?'+urllib.parse.urlencode({'q':query,'limit':limit})
    text,_,_=fetch(url,deadline,2*1024*1024);items=json.loads(text)
    if not isinstance(items,list):raise ValueError('Unexpected paper-search response')
    results=[]
    for item in items[:limit]:
        try:results.append(metadata(item))
        except (ValueError,KeyError,TypeError):continue
    return results

def obtain_paper(item,deadline):
    identity=paper_id(item['paper_id']);errors=[];best=None
    # Keep a requested version exact: HF Markdown is unversioned, so skip it for vN.
    urls=([] if re.search(r'v\d+$',identity) else ['https://huggingface.co/papers/'+identity+'.md'])+['https://arxiv.org/html/'+identity]
    for url in urls:
        try:
            raw,kind,resolved=fetch(url,deadline)
            if 'html' in kind or raw.lstrip().startswith('<!DOCTYPE'):
                parser=PaperHTML();parser.feed(raw);text=normalize_text(''.join(parser.parts))
            else:text=normalize_text(raw)
            candidate={'text':text,'source_url':resolved,'retrieved_at':datetime.now(timezone.utc).isoformat(),'reading_level':'full_text_available' if is_full_text(text) else 'abstract_or_partial','content_sha256':hashlib.sha256(text.encode()).hexdigest(),'sections':sections(text),'characters':len(text),'errors':list(errors)}
            if candidate['reading_level']=='full_text_available':return {**item,**candidate}
            if best is None or len(text)>len(best['text']):best=candidate
        except Exception as error:errors.append({'url':url,'error':type(error).__name__})
    if best:return {**item,**best,'errors':errors}
    text=item.get('abstract','')
    return {**item,'text':text,'source_url':item['url'],'retrieved_at':datetime.now(timezone.utc).isoformat(),'reading_level':'metadata_only','content_sha256':hashlib.sha256(text.encode()).hexdigest(),'sections':sections(text),'characters':len(text),'errors':errors}
