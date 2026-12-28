"""Reads the subscreen artwork out of your own game files (read only) and writes
bg, ui, find, findui and art.webp here, plus the sprite table inside page.html,
and preview.html: the same page with a pretend game, to try without the mod.
Needs Pillow. The images are the game's: keep them, and any DLL built with them, private."""
import hashlib, json, os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.dirname(os.path.dirname(HERE))
CS="0123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz"
P={2:('b',1),3:('B',1),4:('h',1),5:('H',1),6:('i',1),7:('I',1),8:('q',1),9:('Q',1),12:('I',1),13:('I',1),14:('f',1),15:('d',1)}
b=16
for n in (2,3,4):
    for c in 'bBhHiIqQfd': P[b]=(c,n);b+=1
    if n==4: pass
P.update({48:('b',16),49:('B',16),50:('h',8),51:('H',8),52:('b',1),53:('b',2),54:('b',3),55:('b',4),56:('b',16)})
class N:
    def __init__(s,n): s.name=n;s.attr={};s.val=None;s.kids=[]
    def find(s,n): return next((k for k in s.kids if k.name==n),None)
def kbin(d):
    assert d[0]==0xA0,d[:4]; six=d[1]==0x42
    nl=struct.unpack_from('>I',d,4)[0];p=8;ds=8+nl+4;dp=[ds];bp=[ds];wp=[ds]
    enc={0x80:'shift_jis',0xA0:'utf-8',0x00:'shift_jis',0x20:'ascii',0x60:'euc-jp'}.get(d[2],'utf-8')
    def al(x): return ds+((x-ds+3)&~3)
    def aligned(n):
        if n==1:
            if (bp[0]-ds)%4==0: bp[0]=dp[0];dp[0]+=4
            r=bp[0];bp[0]+=1;return r
        if n==2:
            if (wp[0]-ds)%4==0: wp[0]=dp[0];dp[0]+=4
            r=wp[0];wp[0]+=2;return r
        r=dp[0];dp[0]=al(r+n);return r
    def blob():
        n=struct.unpack_from('>I',d,dp[0])[0];r=d[dp[0]+4:dp[0]+4+n];dp[0]=al(dp[0]+4+n);return r
    root=None;st=[]
    while p<8+nl:
        t=d[p];p+=1;arr=t&64;t&=~64
        if t==190&~64 : st.pop();continue
        if t==191&~64: break
        if six:
            L=d[p];p+=1;nb=(L*6+7)//8;v=int.from_bytes(d[p:p+nb],'big')>>(nb*8-L*6);p+=nb
            nm=''.join(CS[(v>>(6*(L-1-i)))&63] for i in range(L))
        else: L=(d[p]&~64)+1;nm=d[p+1:p+1+L].decode();p+=1+L
        if t==46: st[-1].attr[nm]=blob().rstrip(b'\0').decode(enc,'replace');continue
        n=N(nm)
        if st: st[-1].kids.append(n)
        else: root=n
        st.append(n)
        if t==1: continue
        if t in(10,11):
            x=blob();n.val=x if t==10 else x.rstrip(b'\0').decode(enc,'replace');continue
        c,k=P[t];sz=struct.calcsize('>'+c)
        if arr: x=blob();n.val=struct.unpack('>%d%s'%(len(x)//sz,c),x)
        else:
            o=aligned(sz*k);n.val=struct.unpack_from('>%d%s'%(k,c),d,o)
    return root
def unesc(n):
    n=n.replace('_E','.').replace('__','_');return n[1:] if n[:1]=='_' and n[1:2].isdigit() else n
def load(path):
    d=open(path,'rb').read();ver=struct.unpack_from('>H',d,4)[0];end=struct.unpack_from('>I',d,16)[0]
    r=kbin(d[36 if ver>1 else 20:end]);out={}
    def w(n,pre):
        for k in n.kids:
            if k.name in('_info_','_super_'): continue
            nm=pre+unesc(k.name)
            if k.val and len(k.val)>=2: out[nm]=d[end+k.val[0]:end+k.val[0]+k.val[1]]
            if k.kids: w(k,nm+'/')
    w(r,'');return out
def lz(d):
    out=bytearray();p=0
    while p<len(d):
        f=d[p];p+=1
        for i in range(8):
            if f>>i&1:
                if p>=len(d): break
                out.append(d[p]);p+=1
            else:
                if p+1>=len(d): return bytes(out)
                w=d[p]<<8|d[p+1];p+=2;pos=w>>4;ln=(w&15)+3
                if pos==0: return bytes(out)
                for _ in range(ln): out.append(out[-pos] if pos<=len(out) else 0)
    return bytes(out)
def tex(f,comp): 
    if comp!='avslz': return f
    u,c=struct.unpack_from('>II',f);return lz(f[8:8+c])[:u] if len(f)>8 and len(f)==c+8 else f
md5=lambda s:hashlib.md5(s.encode()).hexdigest()
def descr(a,bsi):
    d=bytearray(a);o=0
    for i in range(0,len(bsi)-1,2):
        w=struct.unpack_from('<H',bsi,i)[0]
        if w==0: break
        o+=(w&0x7F)*2;t=w>>13;l=((w>>7)&0x3F)+1
        if t==0: o+=256*l;continue
        n={1:2,2:4,3:8}[t]
        for _ in range(l): d[o:o+n]=d[o:o+n][::-1];o+=n
    so,sz=struct.unpack_from('<II',d,48)
    for i in range(sz): d[so+i]=(d[so+i]-128-i)&0xFF
    return bytes(d)
class Swf:
    def __init__(s,a,bsi):
        d=s.d=descr(a,bsi);s.h=struct.unpack_from('<4sIHHIHHHH',d,0);s.so,s.sz=struct.unpack_from('<II',d,48)
        s.name=s.st(s.h[3]);s.sprites={};s.shapes={};s.other={}
        s.exports=[struct.unpack_from('<HH',d,struct.unpack_from('<I',d,40)[0]+4*i) for i in range(struct.unpack_from('<H',d,32)[0])]
        s.root=s.tags(struct.unpack_from('<I',d,36)[0])
    def st(s,o): e=s.d.index(0,s.so+o);return s.d[s.so+o:e].decode('utf-8','replace')
    def tags(s,b):
        d=s.d;nf,nc,fc,tc,no,fo,to=struct.unpack_from('<HHIIIII',d,b);fr=[struct.unpack_from('<I',d,b+fo+4*i)[0] for i in range(fc)]
        lab={}
        for i in range(nc): f,o=struct.unpack_from('<HH',d,b+no+4*i);lab[s.st(o)]=f
        T=[];p=b+to
        for _ in range(tc):
            w=struct.unpack_from('<I',d,p)[0];i,z=w>>22,w&0x3FFFFF;T.append((i,p+4,z));p+=4+((z+3)&~3)
        out=[]
        for i,o,z in T: out.append(s.tag(i,o,z))
        return {'labels':lab,'frames':[(f&0xFFFFF,f>>20) for f in fr],'tags':out}
    def tag(s,i,o,z):
        d=s.d
        s.other[i]=s.other.get(i,0)+1
        return (i,o,z)
from PIL import Image
fs=[load(GAME+'/data/graphics/ver07/submonitor.ifs'),load(GAME+'/data/graphics/ver07/submonitor_ja.ifs')]
imgs={}
for f in fs:
    r=kbin(f['tex/texturelist.xml'])
    for t in r.kids:
        W,H=t.find('size').val
        for i in t.kids:
            if i.name=='image': imgs[i.attr['name']]=(f,t.attr['format'],W,H,[v//2 for v in i.find('imgrect').val],[v//2 for v in i.find('uvrect').val])
cache={}
def image(n):
    if n in cache: return cache[n]
    f,fmt,W,H,(l,r,t,b),uv=imgs[n];d=tex(f['tex/'+md5(n)],'avslz');w,h=r-l,b-t
    im=Image.frombytes('RGBA',(w,h),d[:w*h*4],'raw','BGRA') if fmt=='argb8888rev' else Image.frombytes('RGBA',(w+3&~3,h+3&~3),d,'bcn',3)
    cache[n]=(im,l,t,W,H);return cache[n]
def shape(name,i):
    g=fs[0].get('geo/'+md5('%s_shape%d'%(name,i)))
    if not g: return []
    vc,tc,cc,lc,rc,_=struct.unpack_from('>6H',g,20);vo,to,co,lo,ro=struct.unpack_from('>5I',g,32)
    V=[struct.unpack_from('>2f',g,vo+8*k) for k in range(vc)];T=[struct.unpack_from('>2f',g,to+8*k) for k in range(tc)]
    L=[]
    for k in range(lc): o=struct.unpack_from('>I',g,lo+4*k)[0];L.append(g[o:g.index(0,o)].decode())
    out=[]
    for k in range(rc):
        m,fl,t1,t2,n,_,rgba,tr=struct.unpack_from('>4B2H2I',g,ro+16*k);ix=struct.unpack_from('>%dH'%n,g,tr)
        P=[V[j] for j in ix];out.append((L[t1] if fl&2 and t1<len(L) else None,rgba,P,[T[j] for j in ix] if T and fl&2 else None))
    return out
class Obj: pass
def place(x,o,z):
    d=x.d;fl=struct.unpack_from('<I',d,o)[0];p=o+4;q=Obj();q.fl=fl
    q.depth,q.oid=struct.unpack_from('<HH',d,p);p+=4;q.src=q.label=q.m=q.t=q.org=q.col=q.bc=None
    if fl&2: q.src=struct.unpack_from('<H',d,p)[0];p+=2
    if fl&0x10: p+=2
    if fl&0x20: q.label=x.st(struct.unpack_from('<H',d,p)[0]);p+=2
    if fl&0x40: p+=2
    if fl&0x20000: p+=1
    p=o+((p-o+3)&~3)
    if fl&0x100: q.m=[v/1024 for v in struct.unpack_from('<ii',d,p)];p+=8
    if fl&0x200: q.bc=[v/1024 for v in struct.unpack_from('<ii',d,p)];p+=8
    if fl&0x400: q.t=[v/20 for v in struct.unpack_from('<ii',d,p)];p+=8
    if fl&0x800: q.col=[v/255 for v in struct.unpack_from('<4h',d,p)];p+=8
    if fl&0x1000: p+=8
    if fl&0x2000: c=d[p:p+4];q.col=[c[3]/255,c[2]/255,c[1]/255,c[0]/255];p+=4
    if fl&0x1000000: q.org=[v/20 for v in struct.unpack_from('<ii',d,o+z-8-(4 if fl&0x40000 else 0))]
    return q
def defs(x):
    x.sp={};x.sh=set()
    for i,o,z in x.root['tags']:
        if i==121: 
            u,s,off=struct.unpack_from('<HHI',x.d,o);x.sp[s]=x.tags(o+off)
            for a,b,c in x.sp[s]['tags']:
                if a==121: raise Exception('nested def')
                if a==132: x.sh.add(struct.unpack_from('<HH',x.d,b)[1])
        if i==132: x.sh.add(struct.unpack_from('<HH',x.d,o)[1])
    x.names={}
    for e,o in x.exports: x.names.setdefault(e,x.st(o))
def display(x,blk,frame):
    live={}
    for n,(a,c) in enumerate(blk['frames'][:frame+1]):
        for i,o,z in blk['tags'][a:a+c]:
            if i==127:
                q=place(x,o,z);k=(q.depth,q.oid)
                if q.fl&1 and k in live:
                    v=live[k]
                    for f in('src','label','m','bc','t','org','col'):
                        if getattr(q,f) is not None: setattr(v,f,getattr(q,f))
                else: live[k]=q
            elif i==128: a1,b1=struct.unpack_from('<HH',x.d,o);live.pop((b1,a1),None) or live.pop((a1,b1),None)
    return [live[k] for k in sorted(live)]
def walk(x,blk,frame,M,path,out,alpha=1,pick=None):
    for q in display(x,blk,frame):
        a,d=q.m or (1,1);b,c=q.bc or (0,0);tx,ty=q.t or (0,0);ox,oy=q.org or (0,0)
        A,B,C,D,E,F=M
        tx-=a*ox+c*oy;ty-=b*ox+d*oy
        N=(A*a+C*b,B*a+D*b,A*c+C*d,B*c+D*d,A*tx+C*ty+E,B*tx+D*ty+F)
        al=alpha*(q.col[3] if q.col else 1);nm=q.label or x.names.get(q.src) or str(q.src);pt=path+'/'+nm
        if q.src in x.sp:
            s=x.sp[q.src];fr=(pick or {}).get(pt,0)
            out.append(('S',pt,q.src,N,al,s['labels'],len(s['frames'])));walk(x,s,min(fr,len(s['frames'])-1),N,pt,out,al,pick)
        else: out.append(('G',pt,q.src,N,al))
def draw(cv,x,items):
    for it in items:
        if it[0]!='G': continue
        _,pt,src,(A,B,C,D,E,F),al=it
        for lab,rgba,P,T in shape(x.name,src):
            Q=[(A*u+C*v+E,B*u+D*v+F) for u,v in P];x0,y0=min(q[0] for q in Q),min(q[1] for q in Q);x1,y1=max(q[0] for q in Q),max(q[1] for q in Q)
            w,h=round(x1-x0),round(y1-y0)
            if w<1 or h<1: continue
            if lab and lab in imgs:
                im,l,t,W,H=image(lab)
                if imgs[lab][0] is not fs[0]: T=[(l/W if p[0]==min(k[0] for k in T) else (l+im.width)/W,t/H if p[1]==min(k[1] for k in T) else (t+im.height)/H) for p in T]
                us=[p[0]*W-l for p in T];vs=[p[1]*H-t for p in T]
                im=im.crop((round(min(us)),round(min(vs)),round(max(us)),round(max(vs))))
                if A<0: im=im.transpose(0)
                if D<0: im=im.transpose(1)
                im=im.resize((w,h))
            elif lab: print('missing',lab,pt);continue
            else: im=Image.new('RGBA',(w,h),((rgba>>24)&255,(rgba>>16)&255,(rgba>>8)&255,rgba&255))
            if al<1: im.putalpha(im.getchannel('A').point(lambda v:int(v*al)))
            
            X,Y=round(x0),round(y0);im=im.crop((max(0,-X),max(0,-Y),im.width,im.height))
            if im.width>0 and im.height>0 and X<1920 and Y<1080: cv.alpha_composite(im,(max(0,X),max(0,Y)))
def go(name,fr=100,cv=None,show=False,skip=()):
    x=Swf(fs[0]['afp/'+md5(name)],fs[0]['afp/bsi/'+md5(name)])
    try: defs(x)
    except Exception as e: print(name,'defs',e);return cv
    n=len(x.root['frames']);out=[];walk(x,x.root,min(fr,n-1),(1,0,0,1,0,0),'',out)
    out=[o for o in out if not any(k in o[1] for k in skip)]
    cv=cv or Image.new('RGBA',(1920,1080),(16,18,28,255));draw(cv,x,out);return cv

PAD=13                                   # some labels are wider than their button
def afp(name,fr):
    x=Swf(fs[0]['afp/'+md5(name)],fs[0]['afp/bsi/'+md5(name)]);defs(x);out=[]
    walk(x,x.root,min(fr,len(x.root['frames'])-1),(1,0,0,1,PAD,0),'',out)
    # selected state: the game hides the label of the other state
    if fr==200 and name in HIDE: out=[o for o in out if not any(l==HIDE[name] for l,*_ in shape(x.name,o[2]))]
    cv=Image.new('RGBA',(1920,1080));draw(cv,x,out);w,h=x.h[6],x.h[8]
    wide=cv.crop((0,0,w+2*PAD,h));l,_,r,_=wide.getbbox()
    return wide if l<PAD or r>w+PAD else wide.crop((PAD,0,PAD+w,h))
HIDE={'option_on':'off','score_style':'text_bt_score_normal','lane_preview':'lane_preview_off'}
def tint(name,rgb):
    im=image(name)[0].crop((1,1,221,23));px=im.split()
    return Image.merge('RGBA',[c.point(lambda v,k=k:int(v*k)) for c,k in zip(px,rgb)]+[px[3]])
ITEMS="""upper_plus upper standard lower option_off early_late_all early_late_critical early_late_near early_late_off
bg_100per bg_75per bg_50per random mirror mirror_rondom rondom_s effective_rate excessive_rate ultra_rate challenge_target
challenge_puc challenge_uc challenge_matching challenge_hiscore challenge_s challenge_aaaplus challenge_aaa best_score_new
best_score_all best_score_all_konasute option_on score_style panel_linecoler_blue panel_linecoler_red panel_linecoler_green
panel_linecoler_yellow fix lane_preview headphone_volume_minus headphone_volume_plus hispeed_arrow_plus tab_option tab_search option_top
option_lighting""".split()
cells={n+str(i):afp(n,(100 if n[:4]=='tab_' else 0,200)[i]) for n in ITEMS for i in (0,1)}
cells['ars0'],cells['ars1']=(image(n)[0].crop((1,1,197,47)) for n in('bt_rate_arsoff','bt_rate_arson'))
PINK,BLUE=(1,0,.5),(0,.5,1)            # the game's own tints for the two words
for n,off,on in(('EARLY',PINK,BLUE),('LATE',BLUE,PINK)):
    cells[n+'0'],cells[n+'1']=tint('early_late_color_'+n,off),tint('early_late_color_'+n,on)
def keypad():                            # panel, key, correct, close and the button that opens it all
    x=Swf(fs[0]['afp/'+md5('tenkey')],fs[0]['afp/bsi/'+md5('tenkey')]);defs(x);out=[]
    walk(x,x.root,100,(1,0,0,1,0,0),'',out)
    def part(paths,box):
        cv=Image.new('RGBA',(1920,1080));draw(cv,x,[o for o in out if any(o[1].startswith(p) for p in paths)]);return cv.crop(cv.getbbox() if not box else box)
    cells['key_panel']=part(['/tenkey_panel_usr'],None)
    cells['key']=part(['/tenkey_num/key_00_usr/18'],None)
    for n in [*range(10),'00']: cells[f'key_{n}']=image(f'tenkey_num_{n}')[0]
    cells['key_del']=part(['/tenkey_delete_usr'],None)
    cells['key_close']=part(['/tenkey_strage_usr'],None)
    m=go('common_frame',cv=Image.new('RGBA',(1920,1080)),skip=('timer','tab_0','notis'))
    cells['key_open']=m.crop((10,7,118,115))
keypad()
cells['knob'],cells['fixbar']=image('option_gauge_bar')[0],image('option_gauge_fixbar')[0]
W=1024;x=y=h=0;pos={}
for k,v in sorted(cells.items(),key=lambda kv:-kv[1].height):
    assert v.getbbox(),k+' is empty'
    if x+v.width+2>W: x=0;y+=h+2;h=0
    pos[k]=[x,y,v.width,v.height];x+=v.width+2;h=max(h,v.height)
atlas=Image.new('RGBA',(W,y+h))
for k,v in cells.items(): atlas.paste(v,tuple(pos[k][:2]))
atlas.save(HERE+'/art.webp',lossless=True,quality=100,method=6)

# Everything that never changes: ui.webp is see-through, for a custom background;
# bg.webp has the game's background baked in, so the normal page draws one picture.
ui=go('common_frame',cv=Image.new('RGBA',(1920,1080)),skip=('tenkey','timer','tab_0','notis'))
ui.save(HERE+'/findui.webp',quality=88,method=6)   # song finder: the same without the settings panels
find=go('bg');find.alpha_composite(ui);find.convert('RGB').save(HERE+'/find.webp',quality=84,method=6)
x=Swf(fs[0]['afp/'+md5('page_option')],fs[0]['afp/bsi/'+md5('page_option')]);defs(x);out=[]
walk(x,x.root,100,(1,0,0,1,0,0),'',out)
dyn='arrow_ volume_minus volume_plus volume_num lane_preview_base fix_usr fixbar slider_bar /option_usr /option_lighting_usr'.split()
panels=[];still=[]
for o in out:
    p=o[1].split('/')
    if o[0]!='G' or any(d in o[1] for d in dyn): continue
    if '/panel_usr/' in o[1]: panels.append(o[1].split('/')[1])
    elif '_base_usr' in o[1]:
        if len(p)==4: still.append(o)                       # titles
    elif len(p)==3 or 'slider_usr' in o[1]: still.append(o)   # slider tracks, headphone box
from PIL import ImageDraw
shade=Image.new('RGBA',ui.size);dr=ImageDraw.Draw(shade)
for i in range(17): X,Y=(163,406,649,891)[i%4],(247,393,539,685,831)[i//4];X=406 if i==16 else X;dr.rectangle((X,Y,X+231,Y+135),fill=(0,0,0,178))
assert len(set(panels))==17,len(set(panels))
ui.alpha_composite(shade);draw(ui,x,still)
ui.alpha_composite(image('challengeoption')[0].crop((1,1,193,35)),(426,706))
ui.save(HERE+'/ui.webp',quality=88,method=6)
bg=go('bg');bg.alpha_composite(ui);bg.convert('RGB').save(HERE+'/bg.webp',quality=84,method=6)
page=open(HERE+'/page.html',encoding='utf-8').read()
new,n=re.subn(r'const ART = .*',lambda m:'const ART = '+json.dumps(pos,separators=(',',':'))+';',page);assert n==1
open(HERE+'/page.html','w',encoding='utf-8',newline='\n').write(new)
print('ok',{f:os.path.getsize(HERE+'/'+f) for f in('bg.webp','ui.webp','find.webp','findui.webp','art.webp')},atlas.size)

import base64
FAKE = """<script>
// Preview only: a pretend game, so the page works without the PC mod.
{
  const v = {lane:[650,100,1000],phones:[5,1,10],sound:[-3,-16,16],draw:[0,-16,16],gauge:[1,0,2],arrange:[0,0,4],elpos:[1,0,4],elstyle:[0,0,2],elms:[2,0,3],bg:[1,0,2],linel:[0,0,3],liner:[1,0,3],chal:[0,0,3],target:[1,0,4],best:[1,0,2],score:[0,0,1],voice:[1,0,1],valk:[1,0,1],avg:[0,0,1],elcolor:[0,0,1],rank:[1,0,1],scrit:[1,0,1],ars:[-1,0,1],fix:[500,0,1],soundms:[0,0,1],drawms:[0,0,1],preview:[0,0,1]};
  const songs = Array.from({length: 40}, (_, i) => [i + 1, 'Sample song ' + (i + 1), '', 'Artist ' + i % 7, '', 'sample', 18000, 20260101 + i, 1 + i % 7, 2 + i % 6, 40, 100, 150 + i % 20, i % 3 ? '' : 170, 180, ''].join('\\t')).join('\\n');
  window.fetch = async path => {
    if (path == 'songs') return new Response(songs);
    if (/^jacket/.test(path)) return new Response('', {status: 404});
    const m = /k=(\\w+)&v=(-?\\d+)/.exec(path);
    if (m) {
      const k = m[1], n = +m[2];
      v[k][0] = k == 'fix' ? n && v.lane[0] : n;
      if (k == 'soundms' || k == 'drawms') { const s = v[k.slice(0, -2)], r = n ? 64 : 16; s[1] = -r; s[2] = r; s[0] = Math.max(-r, Math.min(r, s[0])); }
    }
    return new Response(JSON.stringify({ready: true, open: true, menu: true, song: false, keys: true, jump: 1, v}));
  };
}
</script>
<script>"""
def swap(t,a,b): assert t.count(a)==1,a; return t.replace(a,b)
for f in('bg.webp','ui.webp','find.webp','findui.webp','art.webp'):
    new=swap(new,f'url({f})','url(data:image/webp;base64,'+base64.b64encode(open(HERE+'/'+f,'rb').read()).decode()+')')
new=swap(new,'<script>',FAKE)
new=swap(new,"try { code = localStorage.code || code; } catch {}","code = '00000000';")
new=swap(new,"s.open ? ''","s.open ? 'PREVIEW, not connected to the game'")
open(HERE+'/preview.html','w',encoding='utf-8',newline='\n').write(new)
