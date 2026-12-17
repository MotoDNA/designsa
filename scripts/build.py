#!/usr/bin/env python3
"""designsa.kr 검색용 정적 페이지 만들기.

_src/index.html(화면 원본, sian 시안과 같은 파일)을 바탕으로
  /, /about/, /works/, /works/<현장>/, /contact/, /insta/, 404.html,
  /blog/, /blog/<글>/, sitemap.xml, robots.txt, llms.txt, feed.xml, IndexNow 키 파일
을 만든다. 각 페이지는 자바스크립트 없이도 내용이 보이도록 화면을 미리 그려(프리렌더) 넣는다.

실행: python3 scripts/build.py   (Playwright + Chromium 필요)
관리자 페이지에서 내용을 바꾼 뒤에도 한 번 다시 돌리면 검색용 글이 최신이 된다.
"""
import asyncio, html, json, os, re, datetime, hashlib, mimetypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = json.load(open(os.path.join(ROOT, 'scripts/site.json'), encoding='utf-8'))
POSTS = json.load(open(os.path.join(ROOT, 'scripts/posts.json'), encoding='utf-8'))
O = S['origin']
TODAY = datetime.date.today().isoformat()
SRC = open(os.path.join(ROOT, '_src/index.html'), encoding='utf-8').read()
e = lambda t: html.escape(str(t), quote=True)

ORG_ID = O + '/#org'
ORG = {
    "@type": "HomeAndConstructionBusiness", "@id": ORG_ID,
    "name": S['name'], "alternateName": S['alternateName'], "url": O + '/',
    "logo": O + '/img/logo2-dark.png', "image": O + '/img/sp106.jpg',
    "telephone": S['telephone'], "email": S['email'],
    "founder": {"@type": "Person", "name": S['founder']}, "foundingDate": S['foundingDate'],
    "address": {"@type": "PostalAddress", "streetAddress": S['streetAddress'],
                "addressLocality": S['addressLocality'], "addressRegion": S['addressRegion'], "addressCountry": "KR"},
    "areaServed": S['areaServed'], "sameAs": S['sameAs'],
    "description": "2006년 서울 마포구 망원동에서 시작한 인테리어 업체. 서울 아파트·빌라 전체 리모델링을 주로 한다.",
}
WEBSITE = {"@type": "WebSite", "@id": O + '/#website', "url": O + '/', "name": "디자인SA 인테리어",
           "inLanguage": "ko-KR", "publisher": {"@id": ORG_ID}}


def ld(*items):
    g = {"@context": "https://schema.org", "@graph": [ORG, WEBSITE] + [i for i in items if i]}
    return '<script type="application/ld+json">' + json.dumps(g, ensure_ascii=False).replace('</', '<\\/') + '</script>'


def crumbs(*pairs):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": O + u} for i, (n, u) in enumerate(pairs)]}


def verify_meta():
    v = S.get('verify', {})
    out = []
    if v.get('google'): out.append('<meta name="google-site-verification" content="%s">' % e(v['google']))
    if v.get('naver'): out.append('<meta name="naver-site-verification" content="%s">' % e(v['naver']))
    if v.get('bing'): out.append('<meta name="msvalidate.01" content="%s">' % e(v['bing']))
    return '\n'.join(out)


def head_set(doc, path, title, desc, image=None, extra='', robots=None):
    url = O + path
    doc = doc.replace('<meta name="robots" content="noindex,nofollow">\n', '')
    if robots:
        doc = doc.replace('<head>\n', '<head>\n<meta name="robots" content="%s">\n' % robots, 1)
    doc = doc.replace('<head>\n', '<head>\n<base href="/">\n', 1)
    doc = re.sub(r'<title>.*?</title>', '<title>%s</title>' % e(title), doc, count=1)
    doc = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="%s">' % e(desc), doc, count=1)
    doc = re.sub(r'<meta property="og:title" content="[^"]*">', '<meta property="og:title" content="%s">' % e(title), doc, count=1)
    doc = re.sub(r'<meta property="og:description" content="[^"]*">', '<meta property="og:description" content="%s">' % e(desc), doc, count=1)
    doc = re.sub(r'<meta property="og:url" content="[^"]*">', '<meta property="og:url" content="%s">' % e(url), doc, count=1)
    if image:
        doc = re.sub(r'<meta property="og:image" content="[^"]*">', '<meta property="og:image" content="%s">' % e(image), doc, count=1)
        doc = re.sub(r'<meta property="og:image:width" content="[^"]*">\n<meta property="og:image:height" content="[^"]*">\n', '', doc, count=1)
    add = '<link rel="canonical" href="%s">\n<meta property="og:locale" content="ko_KR">\n<link rel="alternate" type="application/rss+xml" title="디자인SA 블로그" href="%s/feed.xml">\n%s\n%s\n' % (e(url), O, verify_meta(), extra)
    doc = doc.replace('<meta name="twitter:card"', add + '<meta name="twitter:card"', 1)
    return doc


def write(rel, text):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8').write(text)


async def prerender(paths):
    from playwright.async_api import async_playwright
    shell = head_set(SRC, '/', 'x', 'x')

    async def route(r):
        u = r.request.url.split('#')[0].split('?')[0]
        rel = u[len(O):].lstrip('/')
        f = os.path.join(ROOT, rel)
        if rel == '' or rel.endswith('/') or not os.path.splitext(rel)[1]:
            return await r.fulfill(body=shell, content_type='text/html; charset=utf-8')
        if os.path.isfile(f):
            return await r.fulfill(path=f, content_type=mimetypes.guess_type(f)[0] or 'application/octet-stream')
        return await r.fulfill(status=404, body='nf')

    out, data = {}, None
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=__import__('os').environ.get('CHROME_PATH') or None)
        c = await b.new_context(viewport={'width': 1440, 'height': 900})
        await c.route(O + '/**', route)
        pg = await c.new_page()
        errs = []
        pg.on('pageerror', lambda x: errs.append(str(x)))
        for path in paths:
            await pg.goto(O + path)
            await pg.wait_for_function("!document.documentElement.classList.contains('cwait')", timeout=20000)
            await pg.wait_for_timeout(1200)
            out[path] = await pg.evaluate("""()=>{const a=document.getElementById('app').cloneNode(true);
              a.querySelectorAll('.hid,.scrolled').forEach(x=>x.classList.remove('hid','scrolled'));
              return a.innerHTML}""")
            if data is None:
                data = await pg.evaluate("""()=>({order:ORDER.slice(),P:Object.fromEntries(ORDER.map(k=>[k,{id:k,name:P[k].name,py:P[k].py,n:P[k].n,area:P[k].area,line:P[k].line,type:P[k].type||'아파트',hero:P[k].hero||P[k].cover,img:U(P[k].hero||P[k].cover,true)}]))})""")
        await b.close()
    if errs:
        raise SystemExit('화면 오류: ' + '; '.join(errs[:3]))
    return out, data


def fill(doc, inner):
    i = doc.index('<main id="app">') if '<main id="app">' in doc else doc.index('<div id="app">')
    j = doc.index('>', i) + 1
    k = doc.index('</', j)
    assert doc[j:k].strip() == '', 'app 자리가 비어 있지 않음'
    return doc[:j] + inner + doc[k:]


def img_abs(u):
    return u if u.startswith('http') else O + '/' + u.lstrip('/')


def blog_page(post):
    rows = post['rows']
    sizes = ['10평대', '20평대', '30평대']
    bands = ['500만~1,000만원', '1,000만~2,000만원', '2,000만~3,000만원', '3,000만~5,000만원', '1억원 이상']
    cnt = {(s, b): 0 for s in sizes for b in bands}
    for r in rows: cnt[(r[3], r[4])] += 1
    t1 = '<table><thead><tr><th>평형</th>' + ''.join('<th>%s</th>' % e(b) for b in bands) + '<th>합계</th></tr></thead><tbody>' + ''.join(
        '<tr><th>%s</th>%s<td>%d</td></tr>' % (s, ''.join('<td>%s</td>' % (cnt[(s, b)] or '–') for b in bands), sum(cnt[(s, b)] for b in bands)) for s in sizes) + \
        '<tr><th>전체</th>%s<td>%d</td></tr></tbody></table>' % (''.join('<td>%d</td>' % sum(cnt[(s, b)] for s in sizes) for b in bands), len(rows))
    t2 = '<table><thead><tr><th>시공 시기</th><th>지역(서울)</th><th>형태</th><th>평형</th><th>예산 구간</th></tr></thead><tbody>' + ''.join(
        '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % tuple(e(x) for x in r) for r in rows) + '</tbody></table>'
    faq = ''.join('<h3>%s</h3><p>%s</p>' % (e(q), e(a)) for q, a in post['faq'])
    src = ' · '.join('<a href="%s" rel="noopener">%s</a>' % (e(s['url']), e(s['name'])) for s in post['sources'])
    rel = ''.join('<li><a href="%s">%s</a></li>' % (e(u), e(t)) for u, t in post['related'])
    body = f'''<article>
<p class="crumb"><a href="/">홈</a> › <a href="/blog/">블로그</a></p>
<h1>{e(post['title'])}</h1>
<p class="meta">{e(post['author'])} · {post['datePublished']} 작성 · 자료 기준일 {post['data_asof']}</p>
<p class="answer">{e(post['answer'])}</p>
<h2>평형별 예산 구간 (건수)</h2>
<p>디자인SA가 오늘의집을 통해 받은 계약 고객 리뷰 15건(시공 2020년 11월~2026년 6월)의 평형과 예산 구간을 셌습니다. 예산 구간은 고객이 리뷰를 쓸 때 직접 고른 값입니다.</p>
{t1}
<h2>30평대는 7건 중 6건이 3,000만~5,000만원이었습니다</h2>
<p>디자인SA 30평대 전체 리모델링 7건 가운데 6건이 3,000만~5,000만원 구간, 1건(2025년 영등포구 아파트)이 1억원 이상 구간이었습니다(2026년 12월 기준).</p>
<h2>20평대는 5건 중 4건이 3,000만~5,000만원이었습니다</h2>
<p>디자인SA 20평대 전체 리모델링 5건 가운데 4건이 3,000만~5,000만원 구간, 1건(2021년 은평구 아파트)이 2,000만~3,000만원 구간이었습니다(2026년 12월 기준).</p>
<h2>10평대는 3건 모두 2,000만원 아래였습니다</h2>
<p>디자인SA 10평대 리모델링 3건은 1,000만~2,000만원 구간 2건, 500만~1,000만원 구간 1건이었습니다(2026년 12월 기준).</p>
<h2>리뷰 15건 전체 목록</h2>
{t2}
<h2>이 자료를 볼 때 알아 둘 점</h2>
<ul><li>예산은 정확한 금액이 아니라 고객이 고른 구간입니다.</li><li>시공 시기가 2020년부터 2026년까지 걸쳐 있어 자재비·인건비 차이가 있습니다.</li><li>리뷰마다 공사 범위(확장, 가구, 욕실 개수 등)가 다릅니다. 정확한 비용은 현장 실측 뒤 견적으로 확인할 수 있습니다.</li></ul>
<h2>자주 묻는 질문</h2>
{faq}
<p class="src">출처: {src} (수집일 {post['data_asof']})</p>
<h2>함께 보기</h2>
<ul>{rel}</ul>
</article>'''
    LDs = [crumbs(('홈', '/'), ('블로그', '/blog/'), (post['title'], '/blog/%s/' % post['slug'])),
           {"@type": "BlogPosting", "@id": O + '/blog/%s/#post' % post['slug'], "headline": post['title'],
            "description": post['description'], "datePublished": post['datePublished'], "dateModified": post['dateModified'],
            "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID}, "inLanguage": "ko-KR",
            "mainEntityOfPage": O + '/blog/%s/' % post['slug'], "image": O + '/img/sp106.jpg',
            "isBasedOn": [s['url'] for s in post['sources']]},
           {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in post['faq']]}]
    return static_page('/blog/%s/' % post['slug'], post['title'] + ' | 디자인SA', post['description'], body, ld(*LDs))


def blog_index():
    items = ''.join('<li><a href="/blog/%s/"><b>%s</b><span>%s</span><small>%s</small></a></li>' % (
        p['slug'], e(p['title']), e(p['answer']), p['datePublished']) for p in POSTS)
    body = '<p class="crumb"><a href="/">홈</a> › 블로그</p><h1>디자인SA 블로그</h1><p class="meta">디자인SA 시공 기록과 고객 리뷰를 숫자로 정리합니다.</p><ul class="posts">%s</ul><p class="src">시공 일지는 <a href="https://blog.naver.com/design_sa_" rel="noopener">네이버 블로그</a>에도 올립니다.</p>' % items
    return static_page('/blog/', '디자인SA 블로그 | 서울 인테리어 시공 기록과 비용 자료', '디자인SA가 직접 시공한 서울 아파트·빌라 리모델링 기록과 오늘의집 계약 고객 리뷰를 바탕으로 정리한 비용·평형 자료입니다.', body,
                       ld(crumbs(('홈', '/'), ('블로그', '/blog/')), {"@type": "Blog", "@id": O + '/blog/#blog', "name": "디자인SA 블로그", "publisher": {"@id": ORG_ID}, "url": O + '/blog/'}))


def static_page(path, title, desc, body, ldtag):
    return f'''<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/png" href="/img/icon-192.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="canonical" href="{O}{path}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="디자인SA 인테리어">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{O}{path}">
<meta property="og:image" content="{O}/img/sp106.jpg">
<meta property="og:locale" content="ko_KR">
<link rel="alternate" type="application/rss+xml" title="디자인SA 블로그" href="{O}/feed.xml">
{verify_meta()}
{ldtag}
<link href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0;padding:0}}body{{font-family:'Pretendard Variable',Pretendard,-apple-system,sans-serif;color:#1f2420;background:#F7F5F1;line-height:1.75;word-break:keep-all}}
a{{color:inherit}}header{{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:18px clamp(20px,4vw,56px);border-bottom:1px solid #E6E1D8;background:#fff}}
header img{{height:34px;width:auto;display:block}}nav{{display:flex;gap:clamp(12px,2.4vw,32px);font-size:13px;letter-spacing:.1em}}nav a{{text-decoration:none}}
main{{max-width:860px;margin:0 auto;padding:48px 20px 90px}}.crumb{{font-size:13px;opacity:.6;margin-bottom:18px}}
h1{{font-size:clamp(26px,3.4vw,36px);line-height:1.35;font-weight:600}}h2{{font-size:21px;margin:44px 0 12px;line-height:1.45}}h3{{font-size:17px;margin:22px 0 6px}}
.meta{{font-size:13px;opacity:.6;margin-top:10px}}.answer{{margin-top:26px;padding:20px 22px;background:#fff;border-left:3px solid #B08D57;font-size:18px;font-weight:600}}
p,li{{font-size:16px}}ul{{padding-left:20px;margin-top:8px}}li{{margin:4px 0}}
table{{width:100%;border-collapse:collapse;margin:16px 0;font-size:14px;background:#fff}}th,td{{border:1px solid #E6E1D8;padding:9px 10px;text-align:center}}thead th{{background:#EFEBE4}}tbody th{{text-align:left}}
.src{{margin-top:36px;font-size:13px;opacity:.65}}.posts{{list-style:none;padding:0;margin-top:30px}}.posts a{{display:block;padding:22px 0;border-top:1px solid #E6E1D8;text-decoration:none}}.posts b{{display:block;font-size:19px}}.posts span{{display:block;margin-top:6px;opacity:.75}}.posts small{{opacity:.5}}
footer{{border-top:1px solid #E6E1D8;padding:28px clamp(20px,4vw,56px);font-size:13px;opacity:.75;line-height:1.9}}
@media(max-width:640px){{nav{{display:none}}table{{font-size:12px}}th,td{{padding:6px 4px}}}}
</style>
</head>
<body>
<header><a href="/"><img src="/img/logo2-dark.png" alt="디자인SA" width="1200" height="280"></a><nav><a href="/about/">ABOUT</a><a href="/works/">WORKS</a><a href="/contact/">CONTACT</a><a href="/blog/">BLOG</a></nav></header>
<main>{body}</main>
<footer>디자인SA · 대표 김형준 · 사업자등록번호 105-11-95453<br>서울특별시 마포구 월드컵로29길 27, 1층 (망원동) · T. {S['telDisplay']} · M. {S['mobileDisplay']} · E. {S['email']}</footer>
</body>
</html>
'''


async def main():
    pages = ['/', '/about/', '/works/', '/contact/', '/insta/', '/naver-blog/']
    # 현장 목록은 화면 원본에서 읽는다
    _, data = await prerender(['/'])
    ids = data['order']
    pages += ['/works/%s/' % i for i in ids]
    html_by, data = await prerender(pages)
    P = data['P']
    wl = ', '.join('%s %s' % (P[i]['name'], P[i]['py'].replace('PY', '평')) for i in ids[:4])
    meta = {
        '/': ('디자인SA 인테리어ㅣ공식 홈페이지ㅣ서울 지역 전문',
              '일상의 방식과 취향을 담아 오래 만족하는 공간을 만듭니다. 2006년 마포 망원동 디자인SA의 아파트·빌라 리모델링 사례와 리뷰.', None,
              ld({"@type": "WebPage", "@id": O + '/#page', "url": O + '/', "name": "디자인SA 인테리어 공식 홈페이지", "isPartOf": {"@id": O + '/#website'}, "about": {"@id": ORG_ID}})),
        '/about/': ('디자인SA 소개 · 자주 묻는 질문 | 서울 마포 망원동 인테리어',
                    '2006년 마포 망원동에서 시작한 디자인SA 소개. 시공 지역, 주요 공사, 비용 구간, 상담 방법을 정리했습니다.', None,
                    None),
        '/works/': ('시공 사례 | 디자인SA 인테리어 (서울 아파트 리모델링)',
                    '디자인SA가 시공한 서울 아파트 전체 리모델링 사례를 평형별로 모았습니다. 현장 사진과 조명 연출을 확인하세요.', None,
                    ld(crumbs(('홈', '/'), ('시공 사례', '/works/')), {"@type": "CollectionPage", "@id": O + '/works/#page', "url": O + '/works/', "name": "디자인SA 시공 사례", "isPartOf": {"@id": O + '/#website'},
                       "hasPart": [{"@type": "WebPage", "url": O + '/works/%s/' % i, "name": P[i]['name'] + ' ' + P[i]['py'].replace('PY', '평')} for i in ids]})),
        '/contact/': ('상담 신청 | 디자인SA 인테리어 (02-335-0086)',
                      '디자인SA 인테리어 상담 신청. 전화 02-335-0086, 마포구 월드컵로29길 27(망원동). 단지명과 평형을 남겨 주세요.', None,
                      ld(crumbs(('홈', '/'), ('상담 신청', '/contact/')), {"@type": "ContactPage", "@id": O + '/contact/#page', "url": O + '/contact/', "about": {"@id": ORG_ID}})),
        '/insta/': ('인스타그램 | 디자인SA 인테리어', '디자인SA 인스타그램(@design_sa_interior) 최근 게시물입니다.', None, ld(), ),
        '/naver-blog/': ('블로그 | 디자인SA 인테리어', '디자인SA 네이버 블로그(blog.naver.com/design_sa_) 최근 글입니다.', None, ld(), ),
    }
    # about: FAQ는 화면에 보이는 문구(FAQ_A)와 똑같이
    faq = json.loads(re.search(r'var FAQ_A=(\[.*?\]);\n', SRC).group(1))
    t, d, im, _ = meta['/about/']
    meta['/about/'] = (t, d, im, ld(crumbs(('홈', '/'), ('소개', '/about/')), {"@type": "AboutPage", "@id": O + '/about/#page', "url": O + '/about/', "about": {"@id": ORG_ID}},
                                    {"@type": "FAQPage", "@id": O + '/about/#faq', "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}))
    for i in ids:
        p = P[i]
        pyeong = p['py'].replace('PY', '평')
        meta['/works/%s/' % i] = (
            '%s %s 인테리어 | 디자인SA (%s)' % (p['name'], pyeong, p['area']),
            '%s %s %s 리모델링. %s. 디자인SA 시공 사례' % (p['name'], pyeong, p['type'].split(' ')[0], p['line']),
            img_abs(p['img']),
            ld(crumbs(('홈', '/'), ('시공 사례', '/works/'), (p['name'] + ' ' + pyeong, '/works/%s/' % i)),
               {"@type": "WebPage", "@id": O + '/works/%s/#page' % i, "url": O + '/works/%s/' % i, "name": p['name'] + ' ' + pyeong + ' 인테리어',
                "description": p['line'], "image": img_abs(p['img']), "isPartOf": {"@id": O + '/#website'}, "publisher": {"@id": ORG_ID}}))
    for path, inner in html_by.items():
        t, d, im, l = meta[path]
        doc = head_set(SRC, path, t, d, im, l, robots='noindex,follow' if path in ('/insta/', '/naver-blog/') else None)
        write((path.strip('/') + '/index.html') if path != '/' else 'index.html', fill(doc, inner))
    write('404.html', head_set(SRC, '/', '페이지를 찾을 수 없습니다 | 디자인SA', '디자인SA 인테리어', robots='noindex'))
    # blog
    for post in POSTS:
        write('blog/%s/index.html' % post['slug'], blog_page(post))
    write('blog/index.html', blog_index())
    # sitemap (lastmod = 내용이 바뀐 날)
    lm_path = os.path.join(ROOT, 'scripts/lastmod.json')
    lm = json.load(open(lm_path)) if os.path.exists(lm_path) else {}
    urls = [p for p in pages if p not in ('/insta/', '/naver-blog/')] + ['/blog/'] + ['/blog/%s/' % p['slug'] for p in POSTS]
    for u in urls:
        f = os.path.join(ROOT, (u.strip('/') + '/index.html') if u != '/' else 'index.html')
        txt = re.sub(r'<script.*?</script>|<style.*?</style>', '', open(f, encoding='utf-8').read(), flags=re.S)
        h = hashlib.sha1(re.sub(r'<[^>]+>', ' ', txt).encode()).hexdigest()
        if lm.get(u, {}).get('h') != h: lm[u] = {'h': h, 'd': TODAY}
    json.dump(lm, open(lm_path, 'w'), ensure_ascii=False, indent=0)
    write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
          ''.join('  <url><loc>%s%s</loc><lastmod>%s</lastmod></url>\n' % (O, u, lm[u]['d']) for u in urls) + '</urlset>\n')
    bots = ['GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-SearchBot', 'Claude-User', 'PerplexityBot', 'Perplexity-User', 'Google-Extended', 'Yeti', 'Bingbot']
    write('robots.txt', 'User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /apps-script/\nDisallow: /scripts/\n\n' +
          ''.join('User-agent: %s\nAllow: /\nDisallow: /admin\n\n' % b for b in bots) + 'Sitemap: %s/sitemap.xml\n' % O)
    def rfc822(d):
        return datetime.datetime.strptime(d, '%Y-%m-%d').strftime('%a, %d %b %Y 09:00:00 +0900')
    def full(p):
        b = blog_page(p)
        b = b[b.index('<article>'):b.index('</article>') + 10]
        return '<![CDATA[' + b.replace(']]>', ']]&gt;') + ']]>'
    write('feed.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n<title>디자인SA 블로그</title>\n<link>%s/blog/</link>\n<description>디자인SA 인테리어 시공 기록과 비용 자료</description>\n<language>ko</language>\n<atom:link href="%s/feed.xml" rel="self" type="application/rss+xml"/>\n<lastBuildDate>%s</lastBuildDate>\n' % (O, O, rfc822(max(p['dateModified'] for p in POSTS))) +
          ''.join('<item>\n<title>%s</title>\n<link>%s/blog/%s/</link>\n<guid isPermaLink="true">%s/blog/%s/</guid>\n<pubDate>%s</pubDate>\n<author>%s (디자인SA)</author>\n<description>%s</description>\n</item>\n' % (
              e(p['title']), O, p['slug'], O, p['slug'], rfc822(p['datePublished']), S['email'], full(p)) for p in POSTS) + '</channel>\n</rss>\n')
    write(S['indexnowKey'] + '.txt', S['indexnowKey'])
    write('llms.txt', '\n'.join([
        '# 디자인SA (DESIGN SA) 인테리어', '',
        '> 서울특별시 마포구 망원동에 있는 인테리어 업체입니다. 2006년 5월 개업했고, 서울 아파트·빌라 전체 리모델링을 주로 합니다. 대표는 김형준입니다.', '',
        '## 기본 정보',
        '- 업체명: 디자인SA (DESIGN SA, 디자인 SA)',
        '- 주소: 서울특별시 마포구 월드컵로29길 27, 1층 (망원동)',
        '- 전화: 02-335-0086 / 휴대폰 010-3252-0086 / 팩스 02-324-2530',
        '- 이메일: design_sa_@naver.com',
        '- 사업자등록: 105-11-95453 (2006년 5월)',
        '- 오늘의집 계약 고객 평점: 4.9 / 리뷰 15건 (2026년 12월 기준): https://o2o.ohou.se/partner/myhome/11826752?type=reviews',
        '- 네이버 블로그: https://blog.naver.com/design_sa_',
        '- 인스타그램: https://www.instagram.com/design_sa_interior', '',
        '## 주요 페이지',
        '- [홈](%s/): 대표 시공 사진, 고객 리뷰, 진행 절차' % O,
        '- [소개 · 자주 묻는 질문](%s/about/): 업체 소개, 시공 지역·공사 종류·비용 구간 FAQ' % O,
        '- [시공 사례](%s/works/): 평형별 시공 사례' % O,
        '- [상담 신청](%s/contact/): 연락처와 상담 신청 양식' % O,
        '- [블로그](%s/blog/): 시공 기록과 비용 자료' % O, '',
        '## 시공 사례'] + ['- [%s %s](%s/works/%s/): %s' % (P[i]['name'], P[i]['py'].replace('PY', '평'), O, i, P[i]['line']) for i in ids] + [
        '', '## 자료 (1차 출처)'] + ['- [%s](%s/blog/%s/): %s' % (p['title'], O, p['slug'], p['answer']) for p in POSTS] + [
        '', '## 자주 묻는 질문'] + ['- %s %s' % (q, a) for q, a in faq] + ['']))
    print('완료:', len(urls), '개 주소, 현장', len(ids))


asyncio.run(main())
