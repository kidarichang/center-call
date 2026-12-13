import json,re,urllib.parse,subprocess,time
def curl(u,ua="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"):
    return subprocess.run(["curl","-sS","-m","20","-A",ua,u],capture_output=True).stdout.decode('utf8','ignore')
def page(q,start,sort):
    u="https://search.naver.com/search.naver?ssc=tab.cafe.all"+("&nso=so:dd" if sort else "")+"&start=%d&query="%start+urllib.parse.quote(q)
    return [m.group(1) for m in re.finditer(r'href="https://cafe\.naver\.com/(\w+)/(\d+)[^"]*" class="title_link"',curl(u))]
def getj(u):
    for i in range(3):
        try: return json.loads(curl(u,"Mozilla/5.0 (iPhone)"))
        except Exception: time.sleep(1.5)
def info(url):
    g=getj(f"https://apis.naver.com/cafe-web/cafe2/CafeGateInfo.json?cluburl={url}")
    try: g=g['message']['result']; v=g['cafeInfoView']
    except Exception: return dict(url=url,err='gate')
    cid=v['cafeId']
    out=dict(url=url,cafeId=cid,name=v.get('cafeName','').strip(),members=g.get('memberCount'))
    r=getj(f"https://apis.naver.com/cafe-web/cafe-cafeinfo-api/v1.0/cafes/{cid}/ranking")
    try:
        r=r['result']; cur=r['step']['current']
        out.update(grade=cur['name'],bPoint=cur['bPoint'],chart=[c['point'] for c in r['chart']],hist=r['history'])
    except Exception: out['err']='rank'
    return out
def menus(cid):
    r=getj(f"https://apis.naver.com/cafe-web/cafe2/SideMenuList?cafeId={cid}")
    try: return [(m['menuId'],m['menuName'],m.get('lastUpdateDate','')) for m in r['message']['result']['menus']]
    except Exception: return []
