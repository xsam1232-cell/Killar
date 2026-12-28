import re, time

class Card:
    __slots__ = ("pan","mm","yyyy","cvv","brand")
    def __init__(s,p,m,y,c):
        s.pan,s.mm,s.yyyy,s.cvv=p,m,y,c
        s.brand=brand(p)
    def raw(s): return f"{s.pan}|{s.mm}|{s.yyyy}|{s.cvv}"

def brand(p):
    for pat,b in ((r"^4","VISA"),(r"^(5[1-5]|2[2-7])","MASTERCARD"),(r"^3[47]","AMEX"),
                  (r"^(6011|65|64[4-9])","DISCOVER"),(r"^35","JCB"),
                  (r"^3[068]","DINERS"),(r"^62","UNIONPAY")):
        if re.match(pat,p): return b
    return "UNKNOWN"

def luhn(p):
    s,a=0,False
    for d in reversed(p):
        n=int(d)
        if a:
            n*=2
            if n>9: n-=9
        s+=n; a=not a
    return s%10==0

LINE = re.compile(r"^\D*(\d[\d\s\-]*\d)\D+(\d{1,2})\D+(\d{2,4})\D+(\d{3,4})\D*$")

def parse(line):
    m=LINE.match(line.strip())
    if not m: return None
    pan=re.sub(r"\D","",m.group(1))
    mm,yr,cvv=int(m.group(2)),m.group(3),m.group(4)
    yyyy=int(yr) if len(yr)==4 else 2000+int(yr)
    if not (13<=len(pan)<=19) or not luhn(pan): return None
    if not (1<=mm<=12) or yyyy<2020: return None
    b=brand(pan)
    if (b=="AMEX" and len(cvv)!=4) or (b!="AMEX" and len(cvv) not in (3,4)): return None
    return Card(pan,f"{mm:02d}",str(yyyy),cvv)

def expired(c):
    n=time.gmtime()
    return (int(c.yyyy),int(c.mm))<(n.tm_year,n.tm_mon)

def parse_many(raw, cap):
    out,seen=[],set()
    for ln in raw.splitlines():
        if len(out) >= cap: break
        c=parse(ln)
        if c and c.raw() not in seen:
            seen.add(c.raw()); out.append(c)
    return out