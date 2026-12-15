import sys, json, asyncio, os
from playwright.async_api import async_playwright
mode=sys.argv[1]; ep=json.load(open('episode.json'))
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
        pg=await b.new_page(viewport={'width':540,'height':960},device_scale_factor=2)
        errs=[]; pg.on('pageerror',lambda e:errs.append(str(e))); pg.on('console',lambda m: errs.append(m.text) if m.type=='error' else None)
        await pg.add_init_script(f"window.EP={json.dumps(ep)};")
        await pg.goto('http://127.0.0.1:8765/reel.html')
        await pg.wait_for_function('window.READY===true && typeof window.render==="function"',timeout=30000)
        st=await pg.query_selector('#stage')
        if mode=='stills':
            ts=[float(x) for x in sys.argv[2].split(',')]
            for t in ts:
                await pg.evaluate(f'render({t})'); await st.screenshot(path=f'still_{t:05.2f}.jpg',type='jpeg',quality=85)
        else:
            out=sys.argv[2]; os.makedirs(out,exist_ok=True); n=int(ep['duration']*30)
            for i in range(n):
                await pg.evaluate(f'render({i/30})'); await st.screenshot(path=f'{out}/f{i:05d}.jpg',type='jpeg',quality=92)
        print('errors',errs[:5]); await b.close()
asyncio.run(main())
