#!/usr/bin/env python3
"""Look at every page, tab and dialog of a running site, drawn with THIS source tree's css/js/templates.

    UI_URL=https://<site>:8990 UI_USER=... UI_PASS=... UI_OUT=/some/dir \
        python3 scripts/ui-sweep.py LANG THEME WIDTH SHOTS(0|1) [view,view,...]

Read-only: every request that is not a GET is stopped in the browser, except the login and the pack
viewer's read. Prints what a rule can see (cut text, text past its card, touching blocks, weak contrast,
raw i18n keys, wrapped buttons, stray scrollbars) and, with SHOTS=1, saves a screenshot of each view.
The rules do not replace looking: open the screenshots. Pages under /alerting and /cluster-ops ask the
connected Graylog, so run one sweep at a time against a production site, and only the views needed.
"""
import asyncio, sys, os, json, mimetypes, re
from playwright.async_api import async_playwright
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VER=re.search(r'__version__ *= *"([^"]+)"',open(ROOT+'/glogarch/__init__.py').read()).group(1)
try: U,USER,PW,O=(os.environ[k] for k in ('UI_URL','UI_USER','UI_PASS','UI_OUT'))
except KeyError as e: sys.exit(f'set {e.args[0]}')
if len(sys.argv)<5: sys.exit(__doc__)
U=U.rstrip('/'); W=ROOT+'/glogarch/web/static/'; os.makedirs(O,exist_ok=True)
lang,theme,width,shots,only=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]=='1',(sys.argv[5] if len(sys.argv)>5 else '')
first="(s)=>{const e=[...document.querySelectorAll(s)].find(x=>x.offsetParent);if(!e)return false;e.click();return true}"
V=[('dash','/',None),('arch','/archives',None),('archsearch','/archives',"archTab('search')"),
('export','/export',None),('import','/import',None),('jobs','/jobs',None),('sched','/schedules',None),('schednew','/schedules',"openSchedModal()"),('schededit','/schedules',"@[data-act=editSchedule]"),
('notify','/notify-settings',None),('audit','/op-audit',None),('auditapp','/op-audit',"auditTab('app')"),('auditdet','/op-audit',"@[data-act=showAuditDetail]"),
('logs','/logs',None),('reports','/reports',None),('repnew','/reports',"openReportModal()"),('repedit','/reports',"@[data-act=openReportModal][data-arg]"),
('settings','/settings',None),('srvnew','/settings',"openServerModal()"),('srvedit','/settings',"@[data-act=openServerModal][data-arg]"),
('al','/alerting',None),('alnotif','/alerting',"alTab('notifs')"),('alhealth','/alerting',"alTab('health')"),('alchg','/alerting',"alTab('changes')"),('aldet','/alerting',"(async()=>{while(!_al.data)await new Promise(r=>setTimeout(r,200));alShowDef(_al.data.definitions[0].id)})()"),('alrep','/alerting',"(async()=>{while(!_al.data)await new Promise(r=>setTimeout(r,200));_al.selected.add(_al.data.definitions[0].id);alOpenAction('replace')})()"),('alsign','/alerting',"alOpenSignin()"),
('pk','/packs',None),('pklib','/packs',"pkTab('library')"),('pkview','/packs',"@[data-act=pkViewInstalled],[data-act=pkOpenView],table [data-act^=pk]"),('pksign','/packs',"pkOpenSignin()"),
('pvoverview','/packs',"pkTab('library')|@[data-act=pkOpenLibrary]|pkPane('overview')"),
('pvcontents','/packs',"pkTab('library')|@[data-act=pkOpenLibrary]|pkPane('contents')"),
('pvdashboards','/packs',"pkTab('library')|@[data-act=pkOpenLibrary]|pkPane('dashboards')"),
('pvjson','/packs',"pkTab('library')|@[data-act=pkOpenLibrary]|pkPane('json')"),
('pvinstall','/packs',"pkTab('library')|@[data-act=pkOpenLibrary]|pkPane('install')"),
('alact','/alerting',"(async()=>{while(!_al.data)await new Promise(r=>setTimeout(r,200));_al.selected.add(_al.data.definitions[0].id);alOpenAction('add')})()"),
('sec','/security',None),('secinc','/security',"secTab('incidents')"),('secset','/security',"secTab('incidents');secToggleSettings()"),('seccov','/security',"secTab('incidents');secToggleCoverage()"),('secatt','/security',"secTab('incidents');secToggleAttack()"),
('cases','/security',"secTab('cases')"),('casenew','/security',"secTab('cases');caseNew()"),('caseopen','/security',"secTab('cases')|@[data-act=caseOpen]"),
('risk','/security',"secTab('risk')"),('asset','/security',"secTab('risk');assetForm()"),('assetimp','/security',"secTab('risk');assetImportForm()"),
('sigma','/security',"secTab('sigma')"),('sigmaadd','/security',"secTab('sigma');sigmaAddForm()"),('sigmamap','/security',"secTab('sigma');sigmaFieldMapForm()"),('sigmalib','/security',"secTab('sigma');sigmaSubTab('library')"),('slset','/security',"secTab('sigma');sigmaSubTab('library')|slSettingsForm()"),
('ident','/security',"secTab('identity')"),
('ops','/cluster-ops',None),('opsperf','/cluster-ops#perf',None),('opsarr','/cluster-ops#arrival',None),('opsref','/cluster-ops#refused',None),('opsfld','/cluster-ops#fields',None),('opsset','/cluster-ops#setup',None),
('ai','/ai-chat',None),('aiset','/ai-chat',"aiToggleSettings()"),('aitips','/ai-chat',"aiTipsOpen()"),('aiconv','/ai-chat',"@[data-act=aiPickConv]"),('aisched','/ai-chat',"@[data-act=aiOpenConv]|aiScheduleDialog()")]
CHECK=r"""() => { const bad=[], cs=e=>getComputedStyle(e);
 const vis=e=>{ if(!e.checkVisibility||!e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}))return false; const b=e.getBoundingClientRect(); return b.width>2&&b.height>2; };
 const nm=e=>{const c=(typeof e.className==='string'?e.className:'').trim().split(/\s+/).slice(0,2).join('.');return e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(c?'.'+c:'')+' "'+(e.innerText||e.placeholder||e.value||'').trim().replace(/\s+/g,' ').slice(0,28)+'"';};
 const modals=[...document.querySelectorAll('.modal-overlay')].filter(vis); const root=modals.length?modals[modals.length-1]:(document.querySelector('main')||document.body);
 const all=[...root.querySelectorAll('*')].filter(e=>vis(e)&&!e.closest('svg'));
 // 1 page wider than the window
 if(document.documentElement.scrollWidth>innerWidth+1) bad.push('PAGE-WIDE '+document.documentElement.scrollWidth);
 // 2 controls side by side
 const ctl=e=>e.matches('input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=file]),.custom-select-trigger,.dp-trigger,button,select')&&!e.closest('.sub-tabs,.arch-tabs,table,.dp-pop');
 const seen=new Set();
 all.forEach(p=>{ const d=cs(p).display; if(!/flex|grid/.test(d)||p.closest('table'))return; const it=[...p.querySelectorAll('input,button,select,.custom-select-trigger,.dp-trigger')].filter(e=>ctl(e)&&vis(e)&&!e.closest('.secret-field button')); if(it.length<2||it.length>24)return;
  for(let i=0;i<it.length-1;i++)for(let j=i+1;j<Math.min(it.length,i+4);j++){const a=it[i].getBoundingClientRect(),b=it[j].getBoundingClientRect(); if(it[i].contains(it[j])||it[j].contains(it[i]))continue; const ov=Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top); if(ov<Math.min(a.height,b.height)*.4)continue; if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>0)continue; const dc=Math.abs((a.top+a.bottom)/2-(b.top+b.bottom)/2), k=nm(it[i])+'|'+nm(it[j]); if(seen.has(k))continue; if(dc>1.6||Math.abs(a.height-b.height)>7){seen.add(k);bad.push('ROW '+nm(it[i])+' h'+a.height.toFixed(0)+' / '+nm(it[j])+' h'+b.height.toFixed(0)+' off '+dc.toFixed(1));}} });
 // 3 past the card / box
 all.forEach(e=>{ const box=e.parentElement&&e.parentElement.closest('.card,.modal-box,.modal-content,.form-card,.al-hcard,.stat-card,td,th,.perf-box'); if(!box||!root.contains(box))return; const b=e.getBoundingClientRect(),c=box.getBoundingClientRect(); if(b.right<=c.right+1&&b.left>=c.left-1)return; for(let x=e.parentElement;x&&x!==box.parentElement;x=x.parentElement)if(cs(x).overflowX!=='visible')return; if(cs(e).position==='absolute'||cs(e).position==='fixed')return; bad.push('PAST '+nm(e)+' past '+nm(box).split(' "')[0]+' by '+Math.max(b.right-c.right,c.left-b.left).toFixed(0)); });
 // 4 stray scrollbars, 5 cut text
 all.forEach(e=>{ const s=cs(e); if(/auto|scroll/.test(s.overflowY)&&e.scrollHeight>e.clientHeight&&e.scrollHeight-e.clientHeight<=12)bad.push('SCROLLY '+nm(e)+' '+(e.scrollHeight-e.clientHeight)); if(/auto|scroll/.test(s.overflowX)&&e.scrollWidth>e.clientWidth+1&&(e.scrollWidth-e.clientWidth<=16))bad.push('SCROLLX '+nm(e)+' '+(e.scrollWidth-e.clientWidth));
  if(/hidden|clip/.test(s.overflowX)&&e.scrollWidth>e.clientWidth+2&&e.innerText&&!e.title&&!e.closest('[title]')&&s.textOverflow!=='ellipsis'&&![...e.children].some(c=>/auto|scroll/.test(cs(c).overflowX)))bad.push('CUT '+nm(e)+' '+(e.scrollWidth-e.clientWidth));
  if(e.matches('.btn-primary,.btn-secondary,.btn-danger,.btn-sm')&&e.clientHeight>40)bad.push('BTNWRAP '+nm(e)+' h'+e.clientHeight); });
 // 6 text: contrast, raw keys, wraps with room on the right, quotes round Latin
 const P=c=>{const m=c.match(/[\d.]+/g).map(Number),k=/^color/.test(c)?255:1;return[m[0]*k,m[1]*k,m[2]*k,m[3]===undefined?1:m[3]];};
 const bg=e=>{const st=[];for(let x=e;x;x=x.parentElement){if(cs(x).backgroundImage!=='none'&&/gradient/.test(cs(x).backgroundImage))return null;const c=P(cs(x).backgroundColor);if(c[3]>0){st.push(c);if(c[3]>=1)break;}}let r=[255,255,255];st.reverse().forEach(c=>{r=r.map((v,i)=>v*(1-c[3])+c[i]*c[3]);});return r;};
 const L=c=>{const f=c.map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4;});return .2126*f[0]+.7152*f[1]+.0722*f[2];};
 const w=document.createTreeWalker(root,4), ct=new Set();
 while(w.nextNode()){const n=w.currentNode,x=n.data.trim(),e=n.parentElement; if(!x||!vis(e)||e.closest('svg,script,style'))continue;
  if(/^[a-z]{2,}(_[a-z0-9]+)+$/.test(x)&&!e.closest('code,.mono,td,pre,.sl-field'))bad.push('KEY? '+x.slice(0,50)); if(/\bundefined\b|\bNaN\b|\[object |\{[a-z]\}/.test(x)&&!e.closest('code,pre'))bad.push('RAW '+x.slice(0,60));
  if(/[「『][ -~]+[」』]/.test(x)&&document.documentElement.lang!=='en')bad.push('QUOTE '+x.match(/.{0,8}[「『][ -~]+[」』].{0,4}/)[0]);
  const b=bg(e); if(b){const c=P(cs(e).color),a=L([0,1,2].map(i=>c[i]*c[3]+b[i]*(1-c[3]))),d=L(b),r=(Math.max(a,d)+.05)/(Math.min(a,d)+.05); if(r<4&&!e.closest('[disabled],.disabled')){const k=nm(e).split(' "')[0]+r.toFixed(1); if(!ct.has(k)){ct.add(k);bad.push('CONTRAST '+r.toFixed(1)+' '+nm(e));}}}
  if(x.length>25){let q=e;while(q&&/inline/.test(cs(q).display))q=q.parentElement; if(q&&cs(q).maxWidth!=='none'&&!/%$/.test(cs(q).maxWidth)){const mb=q.getBoundingClientRect(),pb=q.parentElement.getBoundingClientRect(); if(mb.height>parseFloat(cs(q).fontSize)*2.6&&pb.right-mb.right>90&&/block/.test(cs(q.parentElement).display))bad.push('EARLYWRAP '+nm(q)+' room '+(pb.right-mb.right).toFixed(0));}}
 }
 // 7 touching blocks, 8 header/value alignment, 9 fonts, 10 wrapped times
 const frame=e=>e.matches('table,textarea,.custom-select')||parseFloat(cs(e).borderTopWidth)>0||(cs(e).backgroundColor!=='rgba(0, 0, 0, 0)');
 all.forEach(e=>{ if(!/block|flex|grid|table/.test(cs(e).display)||/inline/.test(cs(e).display)||e.closest('td,th,.dp-pop,.custom-select-options'))return; let n=e.nextElementSibling; while(n&&(!vis(n)||/absolute|fixed/.test(cs(n).position)))n=n.nextElementSibling; if(!n||!e.innerText.trim())return; if(e.matches('label'))return; if(/absolute|fixed|sticky/.test(cs(e).position))return; const a=e.getBoundingClientRect(),b=n.getBoundingClientRect(); if(b.top<a.bottom-6||Math.min(a.right,b.right)-Math.max(a.left,b.left)<20)return; const g=b.top-a.bottom; if(g<5&&(frame(n)&&n.matches('table,textarea,.card,.btn-primary,.btn-secondary')||n.firstElementChild&&n.firstElementChild.matches('table,textarea')||(frame(n)&&parseFloat(cs(n).borderTopLeftRadius)>3))&&e.closest('.custom-select')===null)bad.push('TOUCH '+nm(e)+' -> '+nm(n).split(' "')[0]+' gap '+g.toFixed(0)); });
 root.querySelectorAll('table').forEach(t=>{ if(!vis(t))return; const hs=[...t.querySelectorAll('thead tr:last-child th')], r=[...t.querySelectorAll('tbody tr')].find(x=>x.children.length===hs.length&&vis(x)); if(!r)return; hs.forEach((h,i)=>{const f=a=>({start:'left','-webkit-center':'center','-webkit-left':'left'}[a]||a); const a=f(cs(h).textAlign),b=f(cs(r.children[i]).textAlign); if(h.innerText.trim()&&r.children[i].innerText.trim()&&a!==b)bad.push('THALIGN '+nm(h)+' '+a+'/'+b);}); });
 const bf=cs(document.body).fontFamily, fs=new Set(); all.forEach(e=>{const f=cs(e).fontFamily; if(f===bf||/mono|courier|consol/i.test(f)||![...e.childNodes].some(n=>n.nodeType===3&&n.data.trim()))return; const k=nm(e).split(' "')[0]; if(!fs.has(k)){fs.add(k);bad.push('FONT '+nm(e)+' '+f.slice(0,20));}});
 all.forEach(e=>{ if(e.children.length>3)return; const n=[...e.childNodes].find(n=>n.nodeType===3&&/^\s*\d{4}[\/-]\d\d[\/-]\d\d \d\d:\d\d/.test(n.data)); if(!n)return; const r=document.createRange(); r.selectNodeContents(n); const h=r.getBoundingClientRect().height; if(h>parseFloat(cs(e).fontSize)*3)bad.push('TIMEWRAP '+nm(e)+' '+h.toFixed(0)); });
 return [...new Set(bad)]; }"""
PG={'/':'dashboard','/archives':'archives','/export':'export','/import':'import','/jobs':'jobs','/schedules':'schedules','/notify-settings':'notify-settings','/op-audit':'op-audit','/logs':'logs','/reports':'reports','/settings':'settings','/alerting':'alerting','/packs':'packs','/security':'security','/cluster-ops':'cluster-ops','/ai-chat':'ai-chat'}
async def settle(page,ms):
    try: await page.wait_for_load_state('networkidle',timeout=ms)
    except Exception as e:          # a page that keeps polling: look at it as it is
        print('still loading:',page.url.rsplit('/',1)[-1],type(e).__name__)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); res={}; blocked=set()
        try:
            c=await b.new_context(ignore_https_errors=True,viewport={'width':width,'height':900})
            await c.add_init_script(f"localStorage.setItem('jt-glogarch-lang','{lang}');localStorage.setItem('jt-glogarch-theme','{theme}')")
            g=await c.new_page(); errs=[]; g.on('pageerror',lambda e:errs.append(str(e)[:150]))
            await g.goto(U+'/login'); await g.fill('input[name=username]',USER); await g.fill('input[name=password]',PW)
            await g.click('button[type=submit]'); await g.wait_for_load_state('domcontentloaded'); await g.wait_for_timeout(1500)
            async def guard(r):
                q=r.request; path=q.url.split('?')[0]
                if '/static/' in path:
                    f=W+path.split('/static/')[1]
                    if os.path.isfile(f): return await r.fulfill(path=f,content_type=mimetypes.guess_type(f)[0] or 'text/plain')
                if q.resource_type=='document' and q.method=='GET' and path.replace(U,'') in PG:
                    from jinja2 import Environment,FileSystemLoader
                    h=Environment(loader=FileSystemLoader(W+'../templates'),autoescape=True).get_template('index.html').render(version=VER,access='full',username='admin',page=PG[path.replace(U,'')])
                    return await r.fulfill(body=h,content_type='text/html; charset=utf-8',headers={'x':'1'})
                if q.method!='GET' and not path.endswith('/packs/view'):
                    blocked.add(q.method+' '+path.replace(U,'')); return await r.abort()
                await r.continue_()
            await c.route('**/*',guard)
            for name,path,act in V:
                if only and name not in only.split(','): continue
                errs.clear()
                try:
                    await g.goto('about:blank'); await g.goto(U+path,wait_until='domcontentloaded')
                    await settle(g,6000)
                    await g.wait_for_timeout(500)
                    note=''
                    for a in (act or '').split('|'):
                        if not a: continue
                        if a[0]=='@':
                            if not await g.evaluate(first,a[1:]): note='no '+a[1:]
                        else: await g.evaluate("a=>{(0,eval)(a);}",a)
                        await settle(g,5000)
                        await g.wait_for_timeout(900)
                    res[name]=[*(['NOTE '+note] if note else []),*('JSERR '+e for e in errs),*(await g.evaluate(CHECK))]
                    if shots: await g.screenshot(path=f'{O}/{name}_{lang}_{theme}_{width}.png',full_page=not await g.evaluate("()=>[...document.querySelectorAll('.modal-overlay')].some(e=>e.checkVisibility())"))
                except Exception as e: res[name]=['ERROR '+str(e).splitlines()[0][:200]]
        finally: await b.close()
        json.dump(res,open(f'{O}/res_{lang}_{theme}_{width}.json','w'),ensure_ascii=False,indent=0)
        for v,f in res.items():
            for x in f: print(f'{v}: {x}')
        print('blocked',sorted(blocked)); print(lang,theme,width,'views',len(res),'findings',sum(map(len,res.values())))
asyncio.run(main())
