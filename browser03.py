from pathlib import Path
import os
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.getenv('CHROMIUM','chromium'))
    t=b.new_page()
    for width in (390,1280):
        t.set_viewport_size(dict(width=width,height=840))
        t.goto(Path('TurboWAT-E03.html').resolve().as_uri())
        assert t.inner_text('#result')=='-20'
        assert 'i32.mul' in t.inner_text('#listing')
        for name,result in [('Wraparound','-2147483648'),('Signed shift','-16777216'),('Chain error','')]:
            t.get_by_text(name,exact=True).click()
            assert t.inner_text('#result')==result
        assert 'byte 6' in t.inner_text('#hex')
        t.fill('#src','a+1')
        assert t.inner_text('#result')=='8'
        t.fill('#src','a+'*1000+'1')
        assert t.inner_text('#result')=='7001'
        assert t.evaluate('document.documentElement.scrollWidth')<=width
        print('PASS offline editor',width)
    b.close()
