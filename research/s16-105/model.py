"""Model complete calls from the generated assembly; invoke after the KNC build."""
import json
from pathlib import Path
import subprocess
import sys

tmp = Path(".scratch")
twin = Path("../../../knc-twin/scripts")
for name in sys.argv[1:] or ["gcc_d1","scheduled_d4","plain_d1","plain_d4","mask_d4","dot_four"]:
    width = 4 if name=="dot_four" else int(name[-1])
    n = 65
    a = [i-7.5 for i in range(8)]
    data = {"unit_of_work":{"description":"one scalar chain update","count":n*width},
            "scenario":{"memory":{"type":"fixed_level","level":"l1"},
                        "branch":{"type":"all_predicted"}},
            "init":{"registers":{"rsp":"0x80000","rsi":"0x10000","rdi":"0x20000",
                                 "rdx":"0x30000","rcx":n},
                    "memory":[{"addr":"0x10000","f64":a},{"addr":"0x30000","f64":[0.25]}]},
            "expected":{"memory":[{"addr":"0x20000","f64":[x+n*.25 for x in a[:width]]}]}}
    if name=="dot_four":
        x=[((i*23)%101-50)*0.125 for i in range(512)]
        cols=[i+64*z+8*y+h for i in range(73,77)
              for z in (-1,0,1) for y in (-1,0,1) for h in (-1,0,1)]
        vals=[26 if j%27==13 else -1 for j in range(108)]
        y=[sum(x[cols[j]]*vals[j] for j in range(i,i+27)) for i in range(0,108,27)]
        data.update(unit_of_work={"description":"one interior output row","count":4},
                    init={"registers":{"rsp":"0x80000","rsi":"0x10000","rdi":"0x20000",
                                       "rdx":"0x30000","rcx":"0x40000","r8":27,
                                       "zmm0":{"f64_broadcast":0}},
                          "memory":[{"addr":"0x10000","f64":x},{"addr":"0x30000","f64":vals},
                                    {"addr":"0x40000","i32":cols}]},
                    expected={"memory":[{"addr":"0x20000","f64":y}]})
    init = tmp/"trial.json"
    init.write_text(json.dumps(data))
    kernel = tmp/(name+".json")
    asm = tmp/("scalar.s" if name.startswith("gcc") else "micro.s")
    convert = subprocess.run([sys.executable,twin/"from_gcc_s.py",asm,"--function",name,
                              "--init",init,"--out",kernel],capture_output=True,text=True)
    print(name,"adapter",convert.returncode,convert.stdout[-1100:],convert.stderr,flush=True)
    if convert.returncode:
        sys.exit(convert.returncode)
    for action in ["bounds","simulate"]:
        dest = tmp/(name+"-"+action)
        p = subprocess.run([sys.executable,twin/"knc_twin.py",action,kernel,
                            "--profile","card-7120-measured","--out",dest,"--force"])
        print(name,action,p.returncode,flush=True)
        if p.returncode:
            sys.exit(p.returncode)

