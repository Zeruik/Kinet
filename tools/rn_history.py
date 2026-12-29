"""Read-only, pinned RN1 room observations. No consumer delivery evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

FILE = "820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f"
BODY = "5c1b1d10530eba14e2b1d10729cdd8e458f42379bf6a2080b3a2fc847fcda7aa"
MAGIC = b"RN1-HISTORY\n"
LIMIT = 262144
AGE = 8000000
TYPES = {1:("temperature","mC","Cel",-273150),2:("humidity","m%RH","%RH",0)}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def digest(b):
    return sha256(b).hexdigest()


def canonical(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"))+"\n").encode("ascii")


def read(path,limit=LIMIT):
    require(path.is_file() and not path.is_symlink(),"regular file required")
    with path.open("rb") as f:
        b=f.read(limit+1)
    require(len(b)<=limit,"file limit")
    return b


def decode(raw,file_sha256,body_sha256=None):
    require(isinstance(raw,bytes) and len(raw)<=LIMIT,"file limit")
    require(raw.startswith(MAGIC) and raw.endswith(b"\n"),"header or incomplete final line")
    lines=raw[len(MAGIC):-1].split(b"\n")
    require(2<=len(lines)<=2049,"need 1 to 2048 records")
    seal=lines.pop()
    body=digest(b"\n".join(lines)+b"\n")
    require(seal==b"END "+body.encode(),"invalid seal or trailing bytes")
    require(file_sha256 is not None or body_sha256 is not None,"trusted digest required")
    require(file_sha256 is None or digest(raw)==file_sha256,"whole-file digest mismatch")
    require(body_sha256 is None or body==body_sha256,"body digest mismatch")
    rows=[]
    previous={}
    frontier=0
    for index,line in enumerate(lines,2):
        def check(ok,reason):
            require(ok,f"line {index}: {reason}")
        check(len(line)<128,"record too long")
        parts=line.split(b" ")
        check(len(parts)==7 and parts[:2]==[b"RN1",b"lab"],"source or format")
        check(all(re.fullmatch(rb"0|-?[1-9][0-9]*",v) for v in parts[2:]),"noncanonical number")
        kind,seq,capture,visible,value=map(int,parts[2:])
        check(kind in TYPES,"unsupported kind")
        field,unit,scaled,minimum=TYPES[kind]
        check(minimum<=value<=100000,"value out of range")
        last,tick=previous.get(kind,(0,-1))
        check(seq==last+1,"gap or duplicate sequence")
        check(tick<capture<=visible<2**63 and frontier<=visible,"invalid simulated clock")
        frontier=visible
        previous[kind]=(seq,capture)
        age=visible-capture
        rows.append(dict(line=index,kind=kind,field=field,seq=seq,capture_ns=str(capture),
                         source_visible_ns=str(visible),age_ns=str(age),outside_budget=age>=AGE,
                         raw_value=value,raw_unit=unit,unit=scaled,
                         value=("-" if value<0 else "")+f"{abs(value)//1000}.{abs(value)%1000:03d}",
                         received_ns=None,predictor_available_ns=None,processed_ns=None))
    return dict(schema="kinet.rn1-history/1",profile="sdk-observation-v1-preview.1",
                clock="sim_ns",source="lab",file_sha256=digest(raw),body_sha256=body,
                exclusive_budget_ns=str(AGE),outside_budget=sum(r["outside_budget"] for r in rows),
                delivery_unknown=len(rows),causal_features=0,rows=rows)


def sample():
    # Independent transcription of numeric facts from the public room example.
    data=[(1,1,0,1,21000),(2,1,0,1,45000),(1,2,10,11,21100),(1,3,20,21,21200),
          (2,2,20,21,45100),(1,4,30,38,21300),(1,5,40,41,21400),
          (2,3,40,41,45200),(1,6,50,51,21500)]
    body="".join(f"RN1 lab {k} {s} {t*1000000} {v*1000000} {x}\n" for k,s,t,v,x in data).encode()
    raw=MAGIC+body+b"END "+digest(body).encode()+b"\n"
    require(digest(raw)==FILE and digest(body)==BODY,"fixture mismatch")
    return raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("demo").add_argument("out",type=Path)
    for name in ("import","verify"):
        cmd=sub.add_parser(name)
        cmd.add_argument("archive",type=Path)
        cmd.add_argument("file_sha256",help="whole file digest or - when --body-sha256 is supplied")
        cmd.add_argument("report",type=Path)
        cmd.add_argument("--body-sha256")
    a=p.parse_args()
    if a.op=="demo":
        base=Path(__file__).parent
        if not __package__:
            import sys
            sys.path.insert(0,str(base.parent))
        from tools.rn_history_view import PAGE
        page=PAGE.replace("SAMPLE_HASH",FILE)
        module=(base/"rn_history.mjs").read_text("utf8").split("// NODE ONLY")[0]
        html=page.replace("/*READER*/",module).encode()
        raw=sample()
        a.out.mkdir()
        for name,b in [("room.rn1",raw),("review.html",html)]:
            with (a.out/name).open("xb") as f:
                f.write(b)
        print("File",FILE,"Body",BODY)
        return
    result=decode(read(a.archive),None if a.file_sha256=="-" else a.file_sha256,a.body_sha256)
    encoded=canonical(result)
    if a.op=="import":
        with a.report.open("xb") as f:
            f.write(encoded)
    else:
        require(read(a.report,2**20)==encoded,"report mismatch")
    print("History",len(result["rows"]),"outside budget",result["outside_budget"],
          "delivery unknown",result["delivery_unknown"],"causal features 0")


if __name__=="__main__":
    try:
        main()
    except FileExistsError:
        raise SystemExit("Destination exists. Choose a fresh path.")
    except OSError:
        raise SystemExit("Cannot read or write file.")
    except ValueError as e:
        raise SystemExit("RN1 refused: "+str(e))
