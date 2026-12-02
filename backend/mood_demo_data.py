"""Lossless fixture storage. No clinical calculations or outcome transformations."""
import json
from pathlib import Path
import re

FORMAT='mood-fixture-dictionary-v1'


def pack(data):
    nodes=[];seen={}
    def encode(value):
        if isinstance(value,dict):node={'o':[[k,encode(v)] for k,v in value.items()]}
        elif isinstance(value,(list,tuple)):node={'a':[encode(v) for v in value]}
        elif isinstance(value,str) and len(value)>80:node={'s':value}
        else:return value
        key=json.dumps(node,ensure_ascii=False,separators=(',',':'))
        if key not in seen:
            seen[key]=len(nodes);nodes.append(node)
        return {'@':seen[key]}
    root=encode(data)
    return dict(format=FORMAT,root=root,nodes=nodes)


def unpack(data):
    if data.get('format')!=FORMAT:return data
    cache={}
    def decode(value):
        if not isinstance(value,dict):return value
        index=value['@']
        if index not in cache:
            node=data['nodes'][index]
            cache[index]=({k:decode(v) for k,v in node['o']} if 'o' in node else
                [decode(v) for v in node['a']] if 'a' in node else node['s'])
        return cache[index]
    return decode(data['root'])


def read_page(path):
    source=Path(path).read_text()
    return unpack(json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',source,re.S).group(1)))
