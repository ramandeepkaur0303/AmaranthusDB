import urllib.request

amaranth_pages = [
    '/', '/about/', '/contact/', '/help/',
    '/genome/species/', '/genome/genes/', '/genome/downloads/', '/genome/statistics/',
    '/genome/blast/', '/genome/jbrowse/', '/genome/sequence-fetch/', '/genome/gene-id-converter/',
    '/genome/dotplot/', '/genome/pathways/', '/genome/expression/', '/genome/variation/',
    '/genome/pangenome/', '/genome/structural-variation/', '/genome/coexpression/',
    '/genome/markers/', '/genome/qtl/', '/genome/sex-determination/', '/genome/synteny/',
    '/genome/passport/',
]

guava_pages = [
    '/', '/about/', '/contact/', '/help/',
    '/genome/species/', '/genome/genes/', '/genome/downloads/', '/genome/statistics/',
    '/genome/blast/', '/genome/jbrowse/', '/genome/sequence-fetch/', '/genome/gene-id-converter/',
    '/genome/dotplot/', '/genome/pathways/', '/genome/expression/', '/genome/variation/',
    '/genome/pangenome/', '/genome/structural-variation/', '/genome/coexpression/',
    '/genome/markers/', '/genome/qtl/', '/genome/synteny/',
    '/genome/passport/',
]

for port, name, pages in [(8000, 'AmaranthDB', amaranth_pages), (8001, 'GuavaGDB', guava_pages)]:
    print(f'\n=== {name} (port {port}) ===')
    fail = False
    for p in pages:
        try:
            code = urllib.request.urlopen(f'http://127.0.0.1:{port}{p}').getcode()
            print(f'  {code} {p}')
        except Exception as e:
            print(f'  FAIL {p} => {e}')
            fail = True
    if not fail:
        print(f'  ** All {len(pages)} pages OK **')
