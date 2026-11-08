import json
MODEL_PATH_KW = ('matting','model','.mnn','hairfly','seg_','parsing','ts_res','pixcook','hash','inpaint','res.zip','bg.zip')
JS = open(r'D:\programss\REA\REA\scripts\p3_model_capture_v2.py',encoding='utf-8').read()
start = JS.index('JS = r"""')
end = JS.index('.replace("%KW%"')
js = JS[start+10:end]
js = js.replace('%KW%', json.dumps(MODEL_PATH_KW)).replace('%LOOKUP%',hex(0x3538a0)).replace('%APPEND%',hex(0xf5a7f0))
for i,l in enumerate(js.splitlines(),1):
    if 25 <= i <= 42:
        print(f'{i:3}: {l}')
