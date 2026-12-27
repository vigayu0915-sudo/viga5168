"""VIGA5168 台股樂園：每日抓資料並產生 _site/index.html
官方來源：臺灣證券交易所、臺灣期貨交易所。只用 Python 內建套件。
任何一項抓不到，就保留上一次的數據與日期，不會留空白。"""
import datetime as dt, html, json, os, pathlib, re, time, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).parent
TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
TWSE = 'https://www.twse.com.tw/rwd/zh/'
TAIFEX = 'https://openapi.taifex.com.tw/v1/'   # 期交所官方 OpenAPI
TOP = 48                                   # 個股清單取成交金額前幾名
EXTRA = ['2330', '2317', '0050', '6446', '2891', '2881', '2454', '2308']   # 一定保留的個股
HIS = {'台積電': '2330', '鴻海': '2317', '聯發科': '2454', '台達電': '2308', '富邦金': '2881', '元大台灣50': '0050'}
problems = []


def fetch(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (VIGA5168 daily updater)'})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            time.sleep(3)                  # 放慢速度，避免造成官方網站負擔
            return body
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(15 * (i + 1))


def twse(path, **q):
    j = json.loads(fetch(TWSE + path + '?' + urllib.parse.urlencode({**q, 'response': 'json'})))
    if j.get('stat') != 'OK':
        raise LookupError(f'{path} {q} 沒有資料：{j.get("stat")}')
    return j


def taifex(name):
    rows = json.loads(fetch(TAIFEX + name).decode('utf-8-sig'))
    if not rows:
        raise LookupError(f'期交所 {name} 沒有資料')
    return rows


def iso_date(s):
    d = re.sub(r'\D', '', str(s))
    return f'{d[:4]}-{d[4:6]}-{d[6:8]}'


num = lambda s: float(re.sub(r'[,\s+]', '', str(s)))
ymd = lambda iso: iso.replace('-', '')
md = lambda iso: '/'.join(str(int(x)) for x in iso.split('-')[1:])


def attempt(label, fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        problems.append(f'{label}：{type(e).__name__} {e}')
        print(f'::warning::{label} 沿用舊資料（{e}）')


# ---------- 台股 ----------
def calendar():
    """最近兩個月每日：日期、成交金額(億)、收盤指數、漲跌點數"""
    first = TODAY.replace(day=1)
    rows = []
    for m in ((first - dt.timedelta(days=1)).replace(day=1), first):
        try:
            data = twse('afterTrading/FMTQIK', date=m.strftime('%Y%m%d'))['data']
        except LookupError:
            continue                       # 月初還沒有交易日
        for r in data:
            y, mo, d = r[0].strip().split('/')
            rows.append((f'{int(y) + 1911}-{mo}-{d}', round(num(r[2]) / 1e8), num(r[4]), num(r[5])))
    if not rows:
        raise LookupError('找不到交易日')
    return sorted(rows)


def quotes(iso):
    """單日全部個股與漲跌家數"""
    tables = twse('afterTrading/MI_INDEX', date=ymd(iso), type='ALLBUT0999')['tables']
    find = lambda ts, key: next((t for t in ts if key in (t.get('title') or '') and t.get('data')), None)
    t = find(tables, '每日收盤行情')
    b = find(tables, '漲跌證券數') or find(twse('afterTrading/MI_INDEX', date=ymd(iso), type='MS')['tables'], '漲跌證券數')
    if not t or not b:
        raise LookupError(f'{iso} 收盤行情還沒公布')
    ix = {f: i for i, f in enumerate(t['fields'])}
    out = []
    for r in t['data']:
        try:
            g = lambda k: num(r[ix[k]])
            o, h, l, c, diff = g('開盤價'), g('最高價'), g('最低價'), g('收盤價'), g('漲跌價差')
        except ValueError:
            continue                       # 當日沒有成交
        sign = re.sub('<.*?>', '', str(r[ix['漲跌(+/-)']])).strip()
        diff = -diff if sign == '-' else diff if sign == '+' else 0
        name = re.sub(r'[,;<>&\s]', '', r[ix['證券名稱']])
        out.append(dict(i=r[ix['證券代號']].strip(), n=name, o=o, h=h, l=l, c=c, d=diff, v=g('成交金額') / 1e8))
    col = b['fields'].index('股票')
    cnt = {r[0][:2]: int(num(str(r[col]).split('(')[0])) for r in b['data']}
    return out, [cnt['上漲'], cnt['下跌'], cnt['持平']]


def intraday(iso, prev, close):
    rows = [(r[0], num(r[1])) for r in twse('TAIEX/MI_5MINS_INDEX', date=ymd(iso))['data']]
    pts, k, cur = [], 0, prev
    for m in range(540, 811, 5):
        t = f'{m // 60:02d}:{m % 60:02d}:00'
        while k < len(rows) and rows[k][0] <= t:
            cur = rows[k][1]
            k += 1
        pts.append(cur)
    if k < 100:
        raise LookupError('盤中指數筆數不足')
    pts[0], pts[-1] = prev, close
    return pts


def update_market(S, cal):
    iso, _, close, chg = cal[-1]
    if S['date'] == iso:
        return
    missed = [r[0] for r in cal if r[0] > S['date']][-38:]
    his = {k: list(v) for k, v in S['his'].items()}
    for d in missed:                       # 漏跑幾天也會補齊
        q, br = quotes(d)
        by = {x['i']: x for x in q}
        for name, code in HIS.items():
            his[name] = (his[name] + [by[code]['c']])[-38:]
    q.sort(key=lambda x: -x['v'])
    pick = q[:TOP] + [x for x in q[TOP:] if x['i'] in EXTRA]
    prev = round(close - chg, 2)
    intra = intraday(iso, prev, close)
    S.update(date=iso, br=br, prev=prev, intra=intra, his=his,
             s=';'.join(','.join([x['i'], x['n']] + [f'{x[k]:g}' for k in 'ohlcd'] + [f"{x['v']:.0f}"]) for x in pick),
             vol=[[r[0], r[1]] for r in cal[-12:]])


def update_fund(S, cal):
    days = [r[0] for r in cal if r[0] <= S['date']][-5:]
    old = S['fund']
    new = {}
    for d in days:
        if d not in old:
            row = {r[0].strip(): num(r[3]) / 1e8 for r in twse('fund/BFI82U', type='day', dayDate=ymd(d))['data']}
            sm = lambda *keys: round(sum(v for k, v in row.items() if k.startswith(keys)), 1)
            old = {**old, d: [sm('外資及陸資'), sm('投信'), sm('自營商')]}
        new[d] = old[d]
    S['fund'] = new


def update_margin(S, cal):
    rows = {r[0]: r for r in S['mg']}
    days = [r[0] for r in cal][-5:]
    newest_missing = False
    for i, d in enumerate(days):
        if d in rows and i < len(days) - 1 and days[i + 1] in rows:
            continue
        try:
            t = next(t for t in twse('marginTrading/MI_MARGN', date=ymd(d), selectType='MS')['tables'] if t.get('data'))
        except (LookupError, StopIteration):
            newest_missing = d == days[-1]
            continue                       # 融資券約晚間 9 點後才公布
        g = {r[0][:4]: r for r in t['data']}
        money, short = g['融資金額'], g['融券(交']
        rows[d] = [d, round(num(money[5]) / 1e5, 2), int(num(short[5]))]
        p = [r[0] for r in cal if r[0] < d]
        if p and p[-1] in rows:            # 證交所以隔日公布的「前日餘額」為準
            rows[p[-1]] = [p[-1], round(num(money[4]) / 1e5, 2), int(num(short[4]))]
    S['mg'] = [rows[k] for k in sorted(rows)][-5:]
    if newest_missing and days[-1] < TODAY.isoformat():
        raise LookupError(f'{days[-1]} 融資券隔天仍抓不到')
    if newest_missing:
        print('最新一日融資券尚未公布，下次執行會補上')


def update_futures(S, cal):
    """OpenAPI 只提供最新一日，所以逐日累積，保留最近五日"""
    rows = {r[0]: r for r in S['fx']}
    hit = [r for r in taifex('MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate')
           if r['ContractCode'].strip() in ('臺股期貨', 'TXF', 'TX') and r['Item'].strip().startswith(('外資', 'FINI'))]
    if not hit:
        raise LookupError('期交所沒有回傳外資台股期貨資料')
    for r in hit:
        d = iso_date(r['Date'])
        rows[d] = [d, int(num(r['OpenInterest(Long)'])), int(num(r['OpenInterest(Short)']))]
    S['fx'] = [rows[k] for k in sorted(rows)][-5:]
    last = cal[-1][0]
    if S['fx'][-1][0] < last < TODAY.isoformat():
        raise LookupError(f'{last} 外資台指期隔天仍抓不到')


# ---------- 匯率、美股、商品 ----------
def update_twd(M):
    rows = sorted((iso_date(r['Date']), float(r['USD/NTD'])) for r in taifex('DailyForeignExchangeRates')
                  if re.fullmatch(r'[\d.]+', str(r['USD/NTD']).strip()))
    c = next(x for x in M['cm'] if x['k'] == 'twd')
    d, now = rows[-1]
    label = md(d) + ' 收盤'
    if len(rows) > 1:
        c['p'] = rows[-2][1]
    elif c['t'] != label:                  # 只回傳一日時，用上次的收盤當前一日
        c['p'] = c['c']
    c.update(c=now, t=label)


def update_licensed(M, key):
    """選用：有公開展示授權的 Twelve Data 金鑰才啟用"""
    def closes(sym):
        j = json.loads(fetch('https://api.twelvedata.com/time_series?' + urllib.parse.urlencode(
            dict(symbol=sym, interval='1day', outputsize=4, apikey=key))))
        time.sleep(6)
        if 'values' not in j:
            raise LookupError(j.get('message', '沒有資料'))
        utc = dt.datetime.now(dt.timezone.utc).date().isoformat()
        v = [x for x in j['values'] if x['datetime'][:10] < utc]
        return v[0]['datetime'][:10], float(v[0]['close']), float(v[1]['close'])

    got = {}
    for row in M['us']['list']:
        r = attempt('美股 ' + row[0], closes, row[0])
        if r:
            got[row[0]] = r
    if len(got) == len(M['us']['list']) and len({r[0] for r in got.values()}) == 1:   # 十檔同一天才一起換
        for row in M['us']['list']:
            d, c, p = got[row[0]]
            row[2:] = [round(c, 2), round((c / p - 1) * 100, 2)]
        M['us']['date'] = d
    for c in M['cm']:
        if c.get('sym'):
            r = attempt('商品 ' + c['n'], closes, c['sym'])
            if r:
                c.update(c=r[1], p=r[2], t=md(r[0]) + ' 收盤')


# ---------- 產生網頁 ----------
def render(S, M):
    js = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    D = {k: S[k] for k in ('date', 'br', 'intra', 'prev', 's', 'his', 'off')}
    D['fund'] = {md(k): v for k, v in S['fund'].items()}
    D['vol'] = [[md(d), v] for d, v in S['vol']]
    short = lambda rows: [[md(r[0]), *r[1:]] for r in rows]
    cm = [{k: v for k, v in c.items() if k != 'sym'} for c in M['cm']]
    t = (ROOT / 'template.html').read_text('utf-8')
    slash = lambda iso: iso.replace('-', '/')
    foot = (f"資料：臺灣證券交易所，{slash(S['date'])} 收盤快照，非即時報價。個股清單為當日成交金額前 {TOP} 名與數檔常看個股。"
            f"融資融券為上市信用交易統計，至 {slash(S['mg'][-1][0])}。外資台指期為臺灣期貨交易所臺股期貨未平倉，至 {slash(S['fx'][-1][0])}。"
            f"美元兌台幣為臺灣期貨交易所每日外幣參考匯率。美股為美東 {slash(M['us']['date'])} 收盤；商品日期標示於各項目。"
            f"美股與商品來源：{html.escape(M['source'])}。僅供資訊與娛樂，非投資建議。")
    for a, b, body in (('/*DATA*/', '/*END*/', f'const D={js(D)};'), ('/*US*/', '/*USEND*/', f"const US={js(M['us'])};"),
                       ('/*CM*/', '/*CMEND*/', f'const CM={js(cm)};'), ('/*MG*/', '/*MGEND*/', f"const MG={js(short(S['mg']))};"),
                       ('/*FX*/', '/*FXEND*/', f"const FX={js(short(S['fx']))};"), ('<!--FOOT-->', '<!--/FOOT-->', foot)):
        i, j = t.index(a) + len(a), t.index(b)
        t = t[:i] + body + t[j:]
    out = ROOT / '_site'
    out.mkdir(exist_ok=True)
    (out / 'index.html').write_text(t, 'utf-8')


def main():
    load = lambda n: json.loads((ROOT / n).read_text('utf-8'))
    S, M = load('data.json'), load('market.json')
    cal = attempt('交易日與大盤', calendar)
    if cal:
        attempt('台股行情', update_market, S, cal)
        attempt('三大法人', update_fund, S, cal)
        attempt('融資融券', update_margin, S, cal)
        attempt('外資台指期', update_futures, S, cal)
    attempt('台幣匯率', update_twd, M)
    if os.environ.get('TWELVE_DATA_KEY'):
        update_licensed(M, os.environ['TWELVE_DATA_KEY'])
    render(S, M)
    (ROOT / 'data.json').write_text(json.dumps(S, ensure_ascii=False, indent=1), 'utf-8')
    (ROOT / 'market.json').write_text(json.dumps(M, ensure_ascii=False, indent=1), 'utf-8')
    (ROOT / 'problems.txt').write_text('\n'.join(problems), 'utf-8')
    print('完成，台股資料日', S['date'], '；問題', len(problems), '項')


if __name__ == '__main__':
    main()
