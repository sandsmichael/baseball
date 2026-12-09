"""Universe-driven Courtyard discovery and dated, grade-specific sale imports.

Public source snapshots are replayable. Direct access failures are explicit;
optional Crawlora access uses configured credentials, never challenge bypasses.
"""
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
import hashlib
import json
import re
from urllib.parse import urlparse, parse_qs, urlencode

import requests
from bball import config
from . import bowman_discounts as market, market_history as history, prospect_review

HOST='https://courtyard.io'
COLORS=r'blue|gold|orange|red|green|purple|black|yellow|pink|wave|shimmer|speckle|sapphire|xfractor|superfractor|atomic|mojo|mini|aqua|fuchsia|raywave'


class Unavailable(Exception): pass


def initialize(db):
    db.execute('''CREATE TABLE IF NOT EXISTS courtyard_players (
        player_id TEXT PRIMARY KEY,name TEXT,season INTEGER,status TEXT DEFAULT 'pending',
        checked_at TEXT,error TEXT,next_page INTEGER DEFAULT 1)''')
    db.execute('''CREATE TABLE IF NOT EXISTS courtyard_sources (
        url TEXT PRIMARY KEY,player_id TEXT,title TEXT,identity TEXT,status TEXT DEFAULT 'pending',
        checked_at TEXT,last_success TEXT,sale_count INTEGER DEFAULT 0,error TEXT,preview_limited INTEGER DEFAULT 0)''')
    db.execute('CREATE TABLE IF NOT EXISTS courtyard_snapshots (digest TEXT PRIMARY KEY,url TEXT,path TEXT,imported_at TEXT)')


def sync_universe(store, season, players):
    saved = history.sales(store)
    with market.database(store) as db:
        initialize(db)
        for p in players:
            db.execute('''INSERT INTO courtyard_players(player_id,name,season) VALUES (?,?,?)
                ON CONFLICT(player_id) DO UPDATE SET name=excluded.name,season=excluded.season''',
                (str(p['prospect_id']),p['Name'],season))
        for pid, rows in saved.items():
            grouped = {}
            for row in rows:
                url = canonical(row.get('source_url') or row.get('url') or '')
                if url: grouped.setdefault(url, []).append(row)
            for url, sales in grouped.items():
                db.execute('''INSERT INTO courtyard_sources(url,player_id,status,sale_count,last_success)
                    VALUES (?,?,'imported',?,?) ON CONFLICT(url) DO UPDATE SET
                    sale_count=excluded.sale_count,status='imported' ''',
                    (url,pid,len(sales),max((r.get('observed_at') or '' for r in sales),default='')))
    return len(players)


def canonical(url):
    parsed=urlparse(url)
    if parsed.scheme not in ('http','https') or parsed.hostname not in ('courtyard.io','www.courtyard.io'):
        return None
    parts=parsed.path.strip('/').split('/')
    if len(parts)!=4 or parts[:2]!=['prices','baseball']:return None
    # Sources are per issue; grade remains in each sale's identity.
    return HOST+'/'+ '/'.join(parts)


def candidate_url(url):
    url=canonical(url)
    if not url:return False
    slug=url.rsplit('/',1)[1]
    return ('refractor' in slug and 'autograph' in url and
            not re.search(r'(?:^|-)(?:'+COLORS+r')(?:-|$)',slug))


def discover_links(text, player):
    words=set(prospect_review.normalize(player['Name']).split())
    urls=set(re.findall(r'https?://(?:www\.)?courtyard\.io/prices/baseball/[^\s<>"\)?]+/[^\s<>"\)?]+',text))
    urls.update(HOST+u for u in re.findall(r'(?<!\w)(/prices/baseball/[^\s<>"\)?]+/[^\s<>"\)?]+)',text))
    return sorted({canonical(u) for u in urls if candidate_url(u) and words.issubset(set(prospect_review.normalize(urlparse(u).path.rsplit('/',1)[-1]).split()))})


def register(store, player_id, urls):
    with market.database(store) as db:
        initialize(db)
        for url in urls:
            url=canonical(url)
            if url:db.execute('INSERT OR IGNORE INTO courtyard_sources(url,player_id) VALUES (?,?)',(url,str(player_id)))


class ReadableHTML(HTMLParser):
    def __init__(self):
        super().__init__();self.out=[];self.ignore=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.ignore+=1
        if self.ignore:return
        if tag in ('h1','h2','h3'):self.out.append('\n'+'#'*int(tag[1])+' ')
        elif tag in ('tr','p','div','section','li'):self.out.append('\n')
        elif tag in ('td','th'):self.out.append(' | ')
        if tag=='a' and dict(attrs).get('href'): self.out.append(' '+dict(attrs)['href']+' ')
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.ignore=max(0,self.ignore-1)
        if not self.ignore and tag in ('tr','h1','h2','h3','p','li'):self.out.append('\n')
    def handle_data(self,data):
        if not self.ignore:self.out.append(data)


def readable(text):
    if re.search(r'<(?:html|table|h1)\b',text,re.I):
        parser=ReadableHTML();parser.feed(text);text=''.join(parser.out)
    return re.sub(r'^L\d+: ?', '',text,flags=re.M)


def page_identity(url,text,player):
    path=urlparse(url).path.split('/')
    set_slug=path[-2];slug=path[-1]
    year=re.match(r'((?:19|20)\d{2})-',set_slug)
    title=re.search(r'^# (.+?) price guide\s*$',text,re.M|re.I)
    if not title or not year:raise ValueError('Missing card-specific heading or set year')
    title=title[1].strip();year=int(year[1])
    words=set(prospect_review.normalize(title).split())
    if not set(prospect_review.normalize(player['Name']).split()).issubset(words):raise ValueError('Player mismatch')
    if not candidate_url(url):raise ValueError('Not a base autograph refractor page')
    issue=re.search(r'\b([A-Z]{1,6}[-]?[A-Z0-9]+|\d+)\s*$',title)
    if not issue:
        issue=re.match(r'#([A-Z0-9-]+)\b',title)
    if not issue:raise ValueError('Card number not unambiguously identified')
    issue=re.sub('[^A-Z0-9]','',issue[1])
    # These families identify the standard /499 refractor; older /500 issues and
    # Update/insert parallels require their own evidence and are NOT inferred.
    if re.fullmatch(r'20\d{2}-bowman-(?:draft-)?chrome-[a-z-]*autographs?',set_slug) and year>=2015 and 'rookie' not in set_slug:
        ident=dict(card_type='bowman-first',set_name='Bowman Chrome 1st',parallel='refractor',year=year,issue=issue)
    elif re.fullmatch(r'20\d{2}-topps-chrome-rookie-autographs?',set_slug) and year>=2015:
        ident=dict(card_type='topps-rookie',set_name='Topps Chrome',parallel='refractor',year=year,issue=issue)
    else:
        raise ValueError('Set/print-run identity needs verification; not assumed to be /499')
    return title,ident


def parse_sales(url,text,player):
    text=readable(text)
    title,ident=page_identity(url,text,player)
    rows=[];grade=None
    for line in text.splitlines():
        line=line.strip().strip('|').strip()
        if line.startswith('## '):
            match=re.fullmatch(r'## PSA (\d+(?:\.5)?) sales',line,re.I)
            grade=float(match[1]) if match else None
        if grade is None or grade<1 or grade>10 or (grade>9 and grade!=10):continue
        m=re.fullmatch(r'([A-Z][a-z]{2} \d{1,2}, \d{4})\s*\|\s*\$([\d,.]+)\s*\|\s*(.+)',line)
        if not m:continue
        try:
            sold_at=datetime.strptime(m[1],'%b %d, %Y').replace(tzinfo=UTC).isoformat()
            price=float(m[2].replace(',',''))
        except ValueError:continue
        venue=re.sub(r'https?://\S+','',m[3]).strip()
        venue=re.sub(r'【.*?†(.*?)】',r'\1',venue).strip()
        if not venue:venue='Courtyard reported sale'
        rows.append(dict(grade=grade,sold_at=sold_at,sold_price=price,marketplace=venue))
    return title,ident,rows,bool(re.search(r'sign in (?:to see|for all)|Latest \d+ of',text,re.I))


def fingerprint(row):
    ident=market.complete_identity(row.get('verified_identity',{}))
    return tuple(ident.get(k) for k in market.IDENTITY_FIELDS)+(row.get('sold_at'),row.get('sold_price'),row.get('marketplace'))


def ingest(store,url,text,player):
    url=canonical(url)
    if not url:raise ValueError('Not a Courtyard baseball card URL')
    register(store,player['prospect_id'],[url])
    now=datetime.now(UTC).isoformat()
    folder=store.path('collectables','bowman_discounts','courtyard-pages').with_suffix('');folder.mkdir(parents=True,exist_ok=True)
    digest=hashlib.sha256((url+'\n'+text).encode()).hexdigest()
    path=folder/(digest+'.txt');path.write_text(text)
    title,ident,parsed,limited=parse_sales(url,text,player)
    existing={fingerprint(r):r for r in history.sales(store,player['prospect_id']) if 'Courtyard' in r.get('source','')}
    rows=[]
    for sale in parsed:
        verified={**ident,'grade':sale['grade']}
        raw={**sale,'verified_identity':verified}
        match=existing.get(fingerprint(raw))
        uid='courtyard:'+hashlib.sha256((str(player['prospect_id'])+str(fingerprint(raw))).encode()).hexdigest()[:24]
        row=dict(item_id=match['item_id'] if match else uid,player_id=str(player['prospect_id']),**sale,
                 title=f"{ident['year']} {title} PSA {sale['grade']:g}",grader='PSA',currency='USD',url=url,source_url=url,
                 source='Courtyard historical sales',observed_at=now,verified_identity=verified,
                 first_card_verified=match.get('first_card_verified',True) if match else False,
                 identity_basis='Exact Courtyard card/year/issue; standard /499 autograph refractor family',
                 observation_kind='reported_sale',public_preview=limited)
        rows.append(row)
    result=history.import_sales(store,player['prospect_id'],rows)
    saved_count=sum(canonical(r.get('source_url',''))==url for r in history.sales(store,player['prospect_id']))
    with market.database(store) as db:
        initialize(db)
        db.execute('''UPDATE courtyard_sources SET title=?,identity=?,status=?,checked_at=?,last_success=?,sale_count=?,error=NULL,preview_limited=? WHERE url=?''',
                   (title,json.dumps(ident),'imported' if saved_count else 'no_public_sales',now,now,saved_count,int(limited),url))
        db.execute('INSERT OR IGNORE INTO courtyard_snapshots VALUES (?,?,?,?)',(digest,url,str(path),now))
    return {**result,'public_sales':len(rows),'preview_limited':limited}


def import_search_snapshots(store,files,players):
    results={'added':0,'sources':0,'needs_review':0};names={str(p['prospect_id']):p for p in players}
    for file in files:
        text=file.read_text()
        for block in text.split('--------------------------------------------------------------------------------'):
            urls=re.findall(r'https?://(?:www\.)?courtyard\.io/prices/baseball/[^\s<>"\)?]+/[^\s<>"\)?]+',block)
            # Search results begin with their source URL; related links never own the body.
            url=canonical(urls[0]) if urls else None
            if not url or not candidate_url(url):continue
            candidates=[p for p in names.values() if discover_links(url,p)]
            if len(candidates)!=1:continue
            player=candidates[0]
            try:
                r=ingest(store,url,block,player);results['added']+=r['added'];results['sources']+=1
            except ValueError as exc:
                register(store,player['prospect_id'],[url]);results['needs_review']+=1
                with market.database(store) as db:
                    db.execute("UPDATE courtyard_sources SET status=CASE WHEN sale_count>0 THEN 'imported' ELSE ? END,error=? WHERE url=?",('pending' if 'Missing card-specific' in str(exc) else 'needs_review',str(exc),url))
    return results


class Client:
    def __init__(self,session=None):
        self.session=session or requests.Session();self.key=config.secret('CRAWLORA_API_KEY')
    def get(self,url):
        if self.key:
            parsed=urlparse(url);parts=parsed.path.strip('/').split('/');params={k:v[0] for k,v in parse_qs(parsed.query).items()}
            if parts[:2]==['prices','search']:
                endpoint='search'
            elif len(parts)==4 and parts[:2]==['prices','baseball']:
                endpoint='card';params.update(category='baseball',set=parts[2],card=parts[3])
            else:raise ValueError('Unsupported Courtyard endpoint')
            r=self.session.get('https://api.crawlora.net/api/v1/courtyard/prices/'+endpoint,params=params,headers={'x-api-key':self.key},timeout=30)
        else:r=self.session.get(url,timeout=20)
        if r.status_code in (401,403,429):raise Unavailable(f'Courtyard access unavailable (HTTP {r.status_code}); existing sales retained')
        r.raise_for_status()
        if self.key:
            payload=r.json()
            if payload.get('code',200)!=200:raise Unavailable('Courtyard reader did not return a successful source response')
            return payload['data']
        return r.text


def provider_text(data):
    text='# '+data.get('heading','')+'\n'
    sales=data.get('sales') or {}
    text+='## '+sales.get('heading','')+'\n'+sales.get('summary','')+'\n'
    for row in sales.get('rows',[]):
        cells=[c.get('text','') for c in row]
        if len(cells)==2:cells.append('Courtyard reported sale')
        text+=' | '.join(cells)+'\n'
    return text


def coverage(store,season):
    with market.database(store) as db:
        initialize(db)
        result={}
        for pid,name,status,error,checked in db.execute('SELECT player_id,name,status,error,checked_at FROM courtyard_players WHERE season=?',(season,)):
            sources=[dict(zip(('url','status','last_success','sale_count','error','preview_limited'),r)) for r in db.execute('SELECT url,status,last_success,sale_count,error,preview_limited FROM courtyard_sources WHERE player_id=?',(pid,))]
            result[pid]={'status':status,'error':error,'checked_at':checked,'sources':sources,'covered':any(s['sale_count']>0 for s in sources)}
    return result


def refresh(store,season,players,budget=400,client=None):
    sync_universe(store,season,players);client=client or Client();requests_used=0;added=0;finished=0
    player_map={str(p['prospect_id']):p for p in players};now=datetime.now(UTC).isoformat()
    status={'status':'running','total':len(players),'completed':0,'added':0,'started_at':now}
    history.state(store,'courtyard_import',status)
    try:
        with market.database(store) as db:
            pending=list(db.execute('SELECT player_id,next_page FROM courtyard_players WHERE season=? ORDER BY checked_at IS NOT NULL,checked_at',(season,)))
        for pid,page in pending:
            if requests_used>=max(1,budget//2):break
            player=player_map[pid]
            url=HOST+'/prices/search?'+urlencode({'q':player['Name']+' autograph refractor','category':'baseball','grader':'PSA','page':page})
            data=client.get(url);requests_used+=1
            text=json.dumps(data) if isinstance(data,dict) else data
            folder=store.path('collectables','bowman_discounts','courtyard-searches').with_suffix('');folder.mkdir(parents=True,exist_ok=True)
            (folder/(pid+'-'+hashlib.sha256(text.encode()).hexdigest()[:16]+'.txt')).write_text(text)
            links=discover_links(text,player);register(store,pid,links)
            next_page=page+1 if (isinstance(data,dict) and data.get('next')) or re.search(r'rel=["\']next["\']',text) else 1
            with market.database(store) as db:
                db.execute('UPDATE courtyard_players SET status=?,checked_at=?,error=NULL,next_page=? WHERE player_id=?',('discovered' if links else 'no_matching_public_pages',now,next_page,pid))
            finished+=1
            history.state(store,'courtyard_import',{**status,'completed':finished,'requests':requests_used,'current':player['Name']})
        with market.database(store) as db:
            sources=list(db.execute("SELECT url,player_id FROM courtyard_sources WHERE status!='needs_review' ORDER BY checked_at IS NOT NULL,checked_at"))
        for url,pid in sources:
            if requests_used>=budget:break
            if pid not in player_map:continue
            try:
                data=client.get(url);requests_used+=1
                if isinstance(data,dict):
                    # Follow each published PSA grade, retaining separate source samples.
                    grades=[g for g in data.get('grades',[]) if str(g.get('value',g.get('grade',''))).lower().startswith('psa')]
                    r=ingest(store,url,provider_text(data),player_map[pid]);added+=r['added']
                    for grade in grades:
                        if requests_used>=budget:break
                        href=grade.get('href')
                        if not href:continue
                        grade_url=HOST+href if href.startswith('/') else href
                        if canonical(grade_url)!=canonical(url):continue
                        gd=client.get(grade_url);requests_used+=1
                        r=ingest(store,url,provider_text(gd),player_map[pid]);added+=r['added']
                else:
                    r=ingest(store,url,data,player_map[pid]);added+=r['added']
            except ValueError as exc:
                with market.database(store) as db:db.execute("UPDATE courtyard_sources SET status=CASE WHEN sale_count>0 THEN 'imported' ELSE 'needs_review' END,error=?,checked_at=? WHERE url=?",(str(exc),now,url))
        summary={'status':'complete' if finished==len(players) and requests_used<budget else 'partial','completed':finished,'total':len(players),'added':added,'requests':requests_used,'finished_at':datetime.now(UTC).isoformat()}
    except (Unavailable,requests.RequestException) as exc:
        summary={'status':'unavailable','completed':finished,'total':len(players),'added':added,'requests':requests_used,'error':str(exc),'finished_at':datetime.now(UTC).isoformat()}
        with market.database(store) as db:
            db.execute("UPDATE courtyard_players SET status='access_unavailable',error=? WHERE season=?",(str(exc),season))
    history.state(store,'courtyard_import',summary)
    return summary
