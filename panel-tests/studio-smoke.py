"""Run with app/server on PYTHONPATH. No microphone, credential files or API requests."""
from pathlib import Path
import tempfile, os, sys, json, time
import studio as m
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    m.CFG=root/'cfg'
    m.RUN=root/'panel'
    m.BASE=root
    m.RUN.mkdir()
    for role in m.ROLES:
        m.unit(role).mkdir()
        (m.unit(role)/'alive').touch()
    m.missing=lambda:[]
    m.setup_state=lambda:dict(stage="ready",percent=100,text="ok")
    def call(op,**kwargs):return m.handle(dict(op='studio.'+op,value=kwargs))
    opt=dict(m.DEFAULT,word='你好小飞',model='',base_url='')
    assert m.keyword('小飞小飞')=='x iǎo f ēi x iǎo f ēi @小飞小飞\n'
    call('save',**opt)
    assert call('start')['enabled']
    assert '你好小飞' in (m.RUN/'keywords.txt').read_text(encoding='utf8')
    call('stop')
    for invalid in ['x','小飞','你好!你好','小飞小飞小飞小飞小飞']:
        try:m.keyword(invalid)
        except ValueError:continue
        raise AssertionError(invalid)
    for invalid in ['https://127.0.0.1/v1','https://[::1]','http://example.com','https://user@example.com/v1']:
        try:m.public_endpoint(invalid)
        except ValueError:continue
        raise AssertionError(invalid)
    from unittest.mock import patch
    with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('198.18.0.4',443))]):
        m.write(m.CFG/'proxy-host','example.org\n')
        m.public_endpoint('https://example.org/v1')
        for bad in ['https://example.net/v1','https://example.org:444/v1','https://198.18.0.4']:
            try:m.public_endpoint(bad)
            except ValueError:continue
            raise AssertionError('proxy allowlist')
    m.public_endpoint=lambda _:None
    opt.update(base_url='https://example.org/v1',model='voice-model',key='mock-only',cloud=True)
    assert call('save',**opt)['has_key']
    opt.update(key='',model='new-model')
    state=call('save',**opt)
    assert state['model']=='new-model' and 'mock-only' not in json.dumps(state)
    assert m.settings()['api_key']=='mock-only'
    opt.update(base_url='https://other.example.org/v1')
    try:call('save',**opt)
    except ValueError:pass
    else:raise AssertionError('key reuse')
    print('settings, keywords, permissions boundary OK')
    if '--kws' in sys.argv:
        source=(Path(m.__file__).parent/'wakeup.py').read_text(encoding='utf8')
        source=source.split('def feed')[0].replace('/run/e11panel/keywords.txt',str(m.RUN/'keywords.txt'))
        for w in ['小飞小飞','你好小飞','小云小云']:
            m.write(m.RUN/'keywords.txt',m.keyword(w))
            ns={'__file__':m.__file__}
            exec(source,ns)
            ns['k'].create_stream()
            del ns
            print(w,'KWS OK')
