"""Minimal S-expression reader/writer for KiCad files."""
import re
class Q(str):
    """quoted string"""
TOK=re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')
def parse(s):
    pos=0;stack=[[]];n=len(s)
    while True:
        m=TOK.match(s,pos)
        if not m or m.end()==pos: break
        pos=m.end()
        if m.group(1): stack.append([])
        elif m.group(2):
            x=stack.pop(); stack[-1].append(x)
        elif m.group(3) is not None:
            stack[-1].append(Q(m.group(3).replace('\\"','"').replace('\\n','\n').replace('\\\\','\\')))
        else: stack[-1].append(m.group(4))
    return stack[0]
def dump(x,ind=0):
    if isinstance(x,Q):
        return '"'+x.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"'
    if not isinstance(x,list): return str(x)
    atoms=all(not isinstance(i,list) for i in x)
    if atoms: return '('+' '.join(dump(i) for i in x)+')'
    out='('+dump(x[0]) if x else '('
    pre='\t'*(ind+1)
    i=1
    while i<len(x) and not isinstance(x[i],list):
        out+=' '+dump(x[i]); i+=1
    for it in x[i:]:
        out+='\n'+pre+dump(it,ind+1)
    return out+'\n'+'\t'*ind+')'
