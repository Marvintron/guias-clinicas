"""Lee los códigos QR de unos PDF con tres lectores independientes y a varias resoluciones.
Uso: python3 leer_qr.py salida.json 'carpeta/*.pdf'
Necesita pymupdf, zxing-cpp, pyzbar, opencv-python-headless y numpy. Cada código sale una vez, con lo que leyó cada lector
y el texto que tiene alrededor, para compararlo con complementos.json. El texto se guarda tal cual, con sus defectos."""
import sys,glob,os,json,warnings
warnings.simplefilter('ignore')
import pymupdf,numpy as np,cv2,zxingcpp
from pyzbar.pyzbar import decode,ZBarSymbol
from multiprocessing import Pool
def pag(a):
    f,i=a;cv2.setNumThreads(1);pg=pymupdf.open(f)[i];R=[]
    def pon(l,u,x,y,w):
        for r in R:
            if abs(r['x']-x)<w*.5+4 and abs(r['y']-y)<w*.5+4:
                r['l'].setdefault(l,set()).add(u);return
        R.append(dict(f=os.path.basename(f),p=i+1,x=x,y=y,w=w,l={l:{u}}))
    big=max(pg.rect.width,pg.rect.height)
    for dpi in (110,200,300):
        d=min(dpi,72*6500/big);k=72/d;q=pg.get_pixmap(dpi=int(d),colorspace=pymupdf.csGRAY);k=72/int(d)
        im=np.frombuffer(q.samples,np.uint8).reshape(q.h,q.w)
        for r in zxingcpp.read_barcodes(im,try_invert=True):
            P=r.position;X=[P.top_left.x,P.bottom_right.x,P.top_right.x,P.bottom_left.x];Y=[P.top_left.y,P.bottom_right.y,P.top_right.y,P.bottom_left.y]
            pon('zxing',r.text,sum(X)/4*k,sum(Y)/4*k,(max(X)-min(X))*k)
        for r in decode(im,symbols=[ZBarSymbol.QRCODE]):
            t=r.rect;pon('zbar',r.data.decode('utf8','replace'),(t.left+t.width/2)*k,(t.top+t.height/2)*k,t.width*k)
        ok,T,B,_=cv2.QRCodeDetector().detectAndDecodeMulti(im)
        if ok:
            for u,b in zip(T,B):
                c=b.mean(0);pon('opencv',u,c[0]*k,c[1]*k,float(b[:,0].max()-b[:,0].min())*k)
    for r in R:
        w=r['w']/2;r['c']=' '.join(pg.get_text('text',clip=pymupdf.Rect(r['x']-w-70,r['y']-w-45,r['x']+w+70,r['y']+w+45)).split())[:220];r['l']={k:sorted(v) for k,v in r['l'].items()}
        r['x'],r['y'],r['w']=map(float,(r['x'],r['y'],r['w']))
    return R
if __name__=='__main__':
    F=sorted(x for g in sys.argv[2:] for x in glob.glob(g));T=[(f,i) for f in F for i in range(len(pymupdf.open(f)))]
    with Pool(4) as P:R=[x for r in P.imap(pag,T,chunksize=2) for x in r]
    json.dump(R,open(sys.argv[1],'w'),ensure_ascii=False,indent=0);print(len(F),'archivos',len(T),'páginas',len(R),'lugares')
