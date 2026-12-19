#!/usr/bin/env python3
"""풍향계(대전/세종 부동산 풍향계) 앤텔레콤 게시판 일일 리포트.

1) 게시판 글 목록 + 조회수 저장, 전날 대비 증가분 계산
2) 키워드 PC/모바일 검색해 풍향계 글 노출 순위 수집
3) 최근 3일 글은 제목 검색으로 수집(누락) 여부 확인
4) out/report_YYMMDD.md, out/풍향계_일일_YYMMDD.xlsx 생성

사용: python3 daily.py  (약 15~20분)
"""
import json, os, re, glob, time, subprocess, collections, urllib.parse, datetime, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '.')
from lib import getj, curl

CAFE_ID, MENU = 29640118, 322
KST = datetime.timezone(datetime.timedelta(hours=9))
now = datetime.datetime.now(KST)
D = now.strftime('%y%m%d')
SKIP_SCAN = '--no-scan' in sys.argv

# ---------- 1. 게시판 목록/조회수 ----------
posts = []
for pg in range(1, 6):
    j = getj(f'https://apis.naver.com/cafe-web/cafe2/ArticleListV2dot1.json?search.clubid={CAFE_ID}'
             f'&search.queryType=lastArticle&search.menuid={MENU}&search.page={pg}&search.perPage=50')
    r = j['message']['result']
    for a in r['articleList']:
        posts.append(dict(id=str(a['articleId']), subject=a['subject'], views=a['readCount'],
                          comments=a.get('commentCount', 0), ts=a['writeDateTimestamp'] // 1000,
                          open=a.get('openArticle')))
    if not r.get('hasNext'):
        break
for p in posts:
    p['date'] = datetime.datetime.fromtimestamp(p['ts'], KST).strftime('%m/%d %H:%M')

vfile = f'views/{D}.json'
json.dump({'at': now.strftime('%Y-%m-%d %H:%M'), 'views': {p['id']: p['views'] for p in posts}},
          open(vfile, 'w'), ensure_ascii=False, indent=0)
prev_files = sorted(f for f in glob.glob('views/*.json') if os.path.basename(f) < f'{D}.json')
prev = json.load(open(prev_files[-1])) if prev_files else None

# ---------- 2. 키워드 검색 ----------
recent = [p for p in posts if now.timestamp() - p['ts'] < 3 * 86400]
pc_kws = [l.strip() for l in open('kw_pc.txt') if l.strip()]
m_kws = [l.strip() for l in open('kw_m.txt') if l.strip()]
os.makedirs('scan', exist_ok=True)
pref = f'scan/{D}'
if not SKIP_SCAN:
    for f in glob.glob(pref + '_*'):
        os.remove(f)
    def chunks(l, n):
        k = (len(l) + n - 1) // n
        return [l[i:i + k] for i in range(0, len(l), k)]
    procs = []
    for i, c in enumerate(chunks(pc_kws, 10)):
        open(f'{pref}_kp{i}.txt', 'w').write('\n'.join(c))
        procs.append(subprocess.Popen(['node', 'run.cjs', f'{pref}_kp{i}.txt', f'{pref}_p{i}.json', 'pc'],
                                      stderr=subprocess.DEVNULL))
    for i, c in enumerate(chunks(m_kws, 2)):
        open(f'{pref}_km{i}.txt', 'w').write('\n'.join(c))
        procs.append(subprocess.Popen(['node', 'run.cjs', f'{pref}_km{i}.txt', f'{pref}_m{i}.json', 'm'],
                                      stderr=subprocess.DEVNULL))
    for pr in procs:
        pr.wait()
    # 빈 결과(검색 차단 등)가 많으면 그 키워드만 잠시 후 한 번 더 검색
    for kind, tag in (('p', 'pc'), ('m', 'm')):
        files = sorted(glob.glob(f'{pref}_{kind}[0-9]*.json'))
        empty_kw = [r['kw'] for f in files for r in json.load(open(f)) if not r['items']]
        if len(empty_kw) < 20:
            continue
        time.sleep(180)
        procs = []
        for i, c in enumerate(chunks(empty_kw, 4)):
            open(f'{pref}_r{kind}{i}.txt', 'w').write('\n'.join(c))
            procs.append(subprocess.Popen(['node', 'run.cjs', f'{pref}_r{kind}{i}.txt', f'{pref}_r{kind}{i}.out', tag],
                                          stderr=subprocess.DEVNULL))
        for pr in procs:
            pr.wait()
        redo = {}
        for f in glob.glob(f'{pref}_r{kind}*.out'):
            for r in json.load(open(f)):
                if r['items']:
                    redo[r['kw']] = r
        for f in files:
            rows = json.load(open(f))
            rows = [redo.get(r['kw'], r) if not r['items'] else r for r in rows]
            json.dump(rows, open(f, 'w'))

junk = re.compile(r'(?<=[가-힣])(LG|KT|가격|유플러스|다이소|앤텔레콤|엘지|요금제KT)|(?<=[격제심])선불')
def analyze(files):
    by = collections.defaultdict(dict); n = empty = 0
    for f in files:
        for r in json.load(open(f)):
            n += 1; empty += not r['items']
            if junk.search(r['kw']):
                continue
            seen = []
            for x in r['items']:
                u = (x['url'] or x['srcUrl']).replace('://m.cafe', '://cafe')
                if x.get('ad') or u in seen:
                    continue
                seen.append(u)
            for i, u in enumerate(seen[:10]):
                m = re.search(r'boodongsan0114/(\d+)', u)
                if m:
                    by[m.group(1)][r['kw']] = min(i + 1, by[m.group(1)].get(r['kw'], 99))
    return by, n, empty
P, pn, pe = analyze(sorted(glob.glob(pref + '_p*.json')))
M, mn, me = analyze(sorted(glob.glob(pref + '_m*.json')))

# ---------- 3. 최근 글 수집 여부 ----------
def indexed(p):
    t = re.sub(r'[^\w\s가-힣]', ' ', p['subject'])
    t = re.sub(r'\s+', ' ', t).strip()
    for q in (p['subject'][:40], t[:40]):
        for base in ('https://search.naver.com/search.naver?ssc=tab.cafe.all&nso=so:dd&query=',
                     'https://search.naver.com/search.naver?ssc=tab.cafe.all&query='):
            if p['id'] in curl(base + urllib.parse.quote(q)):
                return True
    return False
idx = {p['id']: indexed(p) for p in recent}

# ---------- 4. 리포트 ----------
def lab(p):
    return f"{p['date']} {p['subject']}"
L = [f"# 풍향계 일일 리포트 {now.strftime('%m/%d %H:%M')}", '']
if prev:
    L.append(f"조회수 비교 기준: {prev['at']} 저장값")
else:
    L.append('조회수 비교 기준 없음(첫 기록)')
L.append(f'검색 키워드: PC {pn}개(빈 결과 {pe}) / 모바일 {mn}개(빈 결과 {me}), 순위는 광고·중복 제외 1~10위')
L.append('')
tot_p = 0
for p in posts:
    d = P.get(p['id'], {}); m = M.get(p['id'], {})
    tot_p += len(d)
    pv = prev['views'].get(p['id']) if prev else None
    inc = f"+{p['views'] - pv}" if pv is not None else ('신규' if prev else '-')
    L.append(f"## {lab(p)}")
    extra = ''
    if p['id'] in idx:
        extra = ' / 수집: ' + ('됨' if idx[p['id']] else '안 됨(제목 검색 미노출)')
    L.append(f"- 조회수 {p['views']} ({inc}) / 댓글 {p['comments']} / PC 노출 {len(d)}개 · 모바일 {len(m)}개{extra}")
    for lo, hi, name in ((1, 1, '1위'), (2, 3, '2~3위'), (4, 5, '4~5위'), (6, 10, '6~10위')):
        ks = sorted([k for k, v in d.items() if lo <= v <= hi], key=lambda k: (d[k], k))
        if ks:
            L.append(f"- PC {name} ({len(ks)}): " + ', '.join(k if lo == hi else f'{k}({d[k]})' for k in ks))
    m1 = sorted(k for k, v in m.items() if v == 1)
    if m1:
        L.append('- 모바일 1위: ' + ', '.join(m1))
    L.append('')
L.insert(4, f'PC 노출 합계 {tot_p}개 / 모바일 {sum(len(v) for v in M.values())}개')
open(f'out/report_{D}.md', 'w').write('\n'.join(L))

from openpyxl import Workbook
wb = Workbook(); ws = wb.active; ws.title = '글별 요약'
ws.append(['글', '작성', '조회수', '전날 대비', 'PC 노출', 'PC 1위', 'PC 1~5위', '모바일 노출', '수집'])
for p in posts:
    d = P.get(p['id'], {}); m = M.get(p['id'], {})
    pv = prev['views'].get(p['id']) if prev else None
    ws.append([p['subject'], p['date'], p['views'], (p['views'] - pv) if pv is not None else '',
               len(d), sum(v == 1 for v in d.values()), sum(v <= 5 for v in d.values()), len(m),
               ('됨' if idx[p['id']] else '안 됨') if p['id'] in idx else ''])
ws2 = wb.create_sheet('전체 키워드')
ws2.append(['키워드', '글', 'PC 순위', '모바일 순위'])
rows = []
for p in posts:
    d = P.get(p['id'], {}); m = M.get(p['id'], {})
    for k in set(d) | set(m):
        rows.append((k, lab(p), d.get(k, ''), m.get(k, '')))
rows.sort(key=lambda r: (r[2] if r[2] != '' else 99, r[3] if r[3] != '' else 99, r[0]))
for r in rows:
    ws2.append(list(r))
for w, c in ((50, 'A'), (14, 'B')):
    ws.column_dimensions[c].width = w
ws2.column_dimensions['A'].width = 28; ws2.column_dimensions['B'].width = 60
wb.save(f'out/풍향계_일일_{D}.xlsx')
print('\n'.join(L))
print('XLSX', os.path.abspath(f'out/풍향계_일일_{D}.xlsx'))
