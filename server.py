import asyncio, json, os, platform, pty, re, secrets, shlex, shutil, signal, struct, tarfile, fcntl, termios, time, threading, itertools
from collections import deque
from pathlib import Path
import uvicorn
from fastapi import FastAPI, WebSocket, UploadFile, Form, Header, HTTPException
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

SUDO_OK={"netstat","netcat","nc.traditional","cryptcat","ncat"}
IS_ROOT=os.geteuid()==0
ROOT=Path(__file__).parent; WORK=ROOT/"workspace"; WORK.mkdir(exist_ok=True)
TOKEN=secrets.token_urlsafe(24); MAX=500*1024*1024
app=FastAPI(); app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost"])

def f(s): # "flag|description|argument"
    return [(x.split("|")+[""])[:3] for x in s.strip().split("\n")]
NC=f("""-l|Listen for incoming connections
-v|Verbose output
-vv|More verbose output
-n|No DNS lookups
-u|Use UDP instead of TCP
-p|Local port|port
-z|Scan only, send no data
-w|Timeout in seconds|seconds
-k|Keep listening (OpenBSD nc)
-s|Source address|ip
-4|IPv4 only
-6|IPv6 only
-i|Delay between lines or ports|seconds
-N|Close after input ends (OpenBSD)
-q|Quit N seconds after input ends (traditional)|seconds""")
SSH=f("""-p|Remote port|port
-i|Private key file path|path
-v|Verbose
-vv|More debugging
-vvv|Maximum debugging
-X|X11 forwarding (exposes your display)
-Y|Trusted X11 forwarding (higher risk)
-L|Local port forward|8080:localhost:80
-R|Remote forward (opens a port on the server)|9000:localhost:3000
-D|SOCKS proxy|port
-N|No remote command
-T|No terminal
-t|Force terminal
-C|Compression
-4|IPv4 only
-6|IPv6 only
-J|Jump through host|user@host""")
TOOLS={
"netstat":f("""-a|All connections and listening ports
-n|Numeric addresses
-t|TCP
-u|UDP
-l|Listening sockets only
-p|PID and program name
-r|Routing table
-i|Network interfaces
-e|Extended info (-ie is like ifconfig)
-s|Protocol statistics
-c|Refresh continuously
-W|Wide addresses
-o|Timers
-g|Multicast groups
-x|Unix sockets"""),
"netcat":NC, # satisfied by either the nc.openbsd or the plain nc binary — only one is required
"nc.traditional":NC+[["-e","Run a program on connect — not offered here: it turns this tool into a remote-shell backdoor for whoever connects","disabled"]],
"cryptcat":f("""-l|Listen
-v|Verbose
-vv|More verbose
-n|No DNS
-u|UDP
-p|Local port|port
-w|Timeout|seconds
-z|Scan only
-k|Shared key (default key is public: always set one)|secret"""),
"ncat":NC[:12]+f("""--allow|Allow only these IPs or CIDRs, comma separated|list
--deny|Refuse these IPs or CIDRs|list
--ssl|Encrypt with TLS
--ssl-verify|Verify the peer certificate
--ssl-cert|Certificate file|path
--ssl-key|Private key file|path
--ssl-trustfile|CA certificates file|path
--recv-only|Receive only
--send-only|Send only
--max-conns|Connection limit|number
-d|Do not read stdin"""),
"ssh":SSH,
"scp":f("""-P|Remote port|port
-r|Copy folders recursively
-p|Keep times and modes
-v|Verbose
-C|Compression
-i|Private key file path|path
-q|Quiet
-l|Bandwidth limit, Kbit/s|number
-3|Remote to remote through this computer
-O|Use legacy SCP protocol"""),
"tar":f("""-c|Create an archive
-x|Extract (only into an empty workspace; use Safe extract for untrusted files)
-t|List contents
-z|GZIP compression
-v|Show each file
-k|Never overwrite files
--exclude=*.log|Skip .log files
-f|Archive file name (keep this last)|name.tar.gz""")}
BIN={"netcat":["nc.openbsd","nc"]} # only one of these needs to be installed
def resolve_bin(tool): return next((p for b in BIN.get(tool,[tool]) if (p:=shutil.which(b))),None)

def auth(t):
    if not secrets.compare_digest(t or "",TOKEN): raise HTTPException(403,"Bad token")

RAW_DENY=re.compile(r"[;&|`$<>\n\\]") # the Terminal's free-text mode never reaches a shell, but block
                                       # shell-looking characters anyway so nobody mistakes it for one
def build(r):
    tool=r["tool"]; pos=[p for p in r.get("pos",[]) if p]
    if tool not in TOOLS: raise ValueError("Unknown tool")
    if any(p.startswith("-") or "\0" in p for p in pos): raise ValueError("A value cannot start with '-'")
    exe=resolve_bin(tool)
    if not exe: raise ValueError(f"{tool} is not installed")
    if "raw" in r:
        if RAW_DENY.search(r["raw"]): raise ValueError("Only the command's own arguments are run here — no ; | & $ ` > < or line breaks")
        try: args=shlex.split(r["raw"])
        except ValueError as e: raise ValueError(str(e))
        if len(args)>64: raise ValueError("Too many arguments")
        if tool=="nc.traditional" and "-e" in args: raise ValueError("-e is not offered: it turns this tool into a remote-shell backdoor")
        argv=[exe]+args
        if r.get("sudo"):
            if tool not in SUDO_OK: raise ValueError("Elevation is only for netstat and the netcat tools")
            if not IS_ROOT: argv=["sudo","-k","--"]+argv
        return argv
    argv=[exe]; known={x[0]:x[2] for x in TOOLS[tool]}
    for flag,val in r.get("flags",[]):
        if flag not in known: raise ValueError(f"{flag} is not allowed")
        if known[flag]=="disabled": raise ValueError(f"{flag} is not offered here")
        argv.append(flag)
        if known[flag]:
            val=str(val).strip()
            if not val or val.startswith("-"): raise ValueError(f"{flag} needs a value")
            if known[flag] in("port","seconds","number") and not val.isdigit(): raise ValueError(f"{flag} needs a number")
            if known[flag]=="port" and not 0<int(val)<65536: raise ValueError("Port must be 1-65535")
            argv.append(val)
    used=set(argv)
    for a,b in (("-4","-6"),("-l","-z"),("--allow","--deny"),("--recv-only","--send-only"),("-t","-T"),("-c","-x")):
        if {a,b}<=used: raise ValueError(f"{a} and {b} conflict")
    if r.get("sudo"):
        if tool not in SUDO_OK: raise ValueError("Elevation is only for netstat and the netcat tools")
        if not IS_ROOT: argv=["sudo","-k","--"]+argv
    return argv+pos

@app.get("/")
def index(): return FileResponse(ROOT/"static/index.html")

@app.get("/api/tools")
def tools(x_token:str=Header("")):
    auth(x_token)
    return {"os":platform.system(),"root":IS_ROOT,"wsl":"microsoft" in platform.release().lower(),"tools":{k:{"flags":v,"path":resolve_bin(k)} for k,v in TOOLS.items()}}

@app.get("/api/activity")
def activity(x_token:str=Header("")):
    auth(x_token)
    p=ROOT/"audit.log"
    return {"lines":list(deque(p.read_text().splitlines(),maxlen=12)) if p.exists() else []}

@app.post("/api/upload")
async def upload(files:list[UploadFile],paths:str=Form(),pack:int=Form(1),x_token:str=Header("")):
    auth(x_token); names=json.loads(paths); stage=WORK/f"up-{time.time_ns()}"; total=0
    for up,name in zip(files,names):
        dest=(stage/name).resolve()
        if not dest.is_relative_to(stage.resolve()): raise HTTPException(400,"Unsafe path")
        dest.parent.mkdir(parents=True,exist_ok=True)
        with open(dest,"xb") as out:
            while chunk:=await up.read(1<<20):
                total+=len(chunk)
                if total>MAX: raise HTTPException(413,"Over 500 MB")
                out.write(chunk)
    tops=list(stage.iterdir())
    if len(tops)==1 and (tops[0].is_file() or not pack): result=tops[0]
    elif not pack: result=stage
    else:
        result=stage.with_suffix(".tar.gz")
        with tarfile.open(result,"x:gz") as t:
            for p in tops: t.add(p,arcname=p.name)
        shutil.rmtree(stage)
    return {"path":str(result.relative_to(WORK)),"size":result.stat().st_size}

@app.post("/api/extract")
def extract(name:str=Form(),x_token:str=Header("")):
    auth(x_token); src=(WORK/name).resolve()
    if not src.is_relative_to(WORK.resolve()): raise HTTPException(400,"Unsafe path")
    dest=WORK/f"extracted-{time.time_ns()}"
    try:
        with tarfile.open(src) as t:
            if sum(m.size for m in t)>MAX: raise ValueError("Too large")
            t.extractall(dest,filter="data")
    except Exception as e: raise HTTPException(400,str(e))
    return {"path":str(dest)}

@app.get("/api/ls")
def ls(dir:str="",x_token:str=Header("")):
    auth(x_token)
    try:
        base=(WORK/os.path.expanduser(dir or ".")).resolve()
        items=sorted(((e.name,e.is_dir()) for e in os.scandir(base)),key=lambda e:(not e[1],e[0].lower()))
    except OSError as e: return {"cwd":str(dir),"items":[],"error":e.strerror}
    return {"cwd":str(base),"items":items[:500]}

# Jobs live on the server, so they keep running while you move between pages
JOBS={}; IDS=itertools.count(1)
class Job:
    def __init__(self,tool,cmd,pid,fd):
        self.id=next(IDS); self.tool=tool; self.cmd=cmd; self.pid=pid; self.fd=fd
        self.buf=bytearray() if tool=="shell" else bytearray(f"$ {cmd}\r\n".encode())
        self.subs=set(); self.exit=None; self.start=time.time(); self.end=None
    def push(self,data):
        self.buf+=data; del self.buf[:-300000]
        for q in self.subs: q.put_nowait(data)
    def finish(self,code):
        os.close(self.fd); self.fd=None; self.exit=code; self.end=time.time()
        for q in self.subs: q.put_nowait(None)
    def info(self):
        return {"id":self.id,"tool":self.tool,"cmd":self.cmd,"exit":self.exit,"start":self.start,"secs":round((self.end or time.time())-self.start)}
    def signal(self,sig):
        if self.exit is None:
            try: os.killpg(self.pid,sig)
            except PermissionError: os.write(self.fd,b"\x03")
            except ProcessLookupError: pass

def spawn(r,loop):
    tool=r.get("tool"); shell=tool=="shell"
    argv=["/bin/bash","--norc","--noprofile","-i"] if shell else build(r)
    files={}
    for key,mode in(("infile","rb"),("outfile","xb")):
        if r.get(key):
            p=(WORK/r[key]).resolve()
            if not p.is_relative_to(WORK.resolve()): raise ValueError("Send and save files must be inside the workspace")
            files[key]=open(p,mode)
    pid,fd=pty.fork()
    if pid==0:
        try:
            os.chdir(WORK); os.environ["TERM"]="xterm-256color"
            if shell: os.environ.update(PS1=r"\[\e[32m\]\u\[\e[0m\]:\[\e[36m\]\W\[\e[0m\]\$ ",CLICOLOR="1",BASH_SILENCE_DEPRECATION_WARNING="1")
            if "infile" in files: os.dup2(files["infile"].fileno(),0)
            if "outfile" in files: os.dup2(files["outfile"].fileno(),1)
            os.execvp(argv[0],argv)
        finally: os._exit(127)
    for h in files.values(): h.close()
    shown=[os.path.basename(argv[0])]+argv[1:]
    if "cryptcat" in str(tool):
        shown=["***" if i and shown[i-1]=="-k" else a for i,a in enumerate(shown)]
    job=Job(tool,"interactive shell" if shell else shlex.join(shown),pid,fd); JOBS[job.id]=job
    for old in [j.id for j in JOBS.values() if j.exit is not None][:-100]: del JOBS[old]
    def read():
        while True:
            try: data=os.read(fd,4096)
            except OSError: break
            if not data: break
            loop.call_soon_threadsafe(job.push,data)
        _,status=os.waitpid(pid,0)
        loop.call_soon_threadsafe(job.finish,os.waitstatus_to_exitcode(status))
    threading.Thread(target=read,daemon=True).start()
    with open(ROOT/"audit.log","a") as log: log.write(f"{time.ctime()} | {tool} | started\n")
    return job

@app.get("/api/jobs")
def jobs(x_token:str=Header("")):
    auth(x_token); return [j.info() for j in reversed(list(JOBS.values()))]

@app.post("/api/history/clear")
async def clear_history(x_token:str=Header("")):
    auth(x_token)
    (ROOT/"audit.log").unlink(missing_ok=True)
    for i in [j.id for j in JOBS.values() if j.exit is not None]: del JOBS[i]
    return {"ok":True}

@app.post("/api/jobs/{jid}/stop")
async def stop(jid:int,x_token:str=Header("")):
    auth(x_token); job=JOBS.get(jid)
    if not job: raise HTTPException(404,"No such job")
    job.signal(signal.SIGHUP if job.tool=="shell" else signal.SIGTERM)
    asyncio.get_running_loop().call_later(2,job.signal,signal.SIGKILL)
    return {"ok":True}

@app.websocket("/ws")
async def ws(sock:WebSocket):
    if sock.headers.get("origin")!=f"http://{sock.headers.get('host')}": return await sock.close()
    await sock.accept()
    try:
        r=await sock.receive_json()
        if not secrets.compare_digest(r.get("token",""),TOKEN): return await sock.close()
        job=JOBS.get(r["attach"]) if "attach" in r else spawn(r,asyncio.get_running_loop())
        if not job: raise ValueError("That job is no longer available")
    except Exception as e:
        try: await sock.send_json({"error":str(e)}); await sock.close()
        except Exception: pass
        return
    q=asyncio.Queue(); replay=bytes(job.buf); job.subs.add(q)
    if job.exit is not None: q.put_nowait(None)
    async def output():
        try:
            await sock.send_json({"job":job.id})
            await sock.send_bytes(replay)
            while (data:=await q.get()) is not None: await sock.send_bytes(data)
            await sock.send_json({"exit":job.exit,"secs":job.info()["secs"]}); await sock.close()
        except Exception: pass  # the page detached; the job keeps running
    task=asyncio.create_task(output())
    try:
        while True:
            m=await sock.receive_json()
            if job.fd is None: continue
            if "input" in m: os.write(job.fd,m["input"].encode())
            if "size" in m: fcntl.ioctl(job.fd,termios.TIOCSWINSZ,struct.pack("HHHH",m["size"][0],m["size"][1],0,0))
    except Exception: pass
    finally:
        job.subs.discard(q); task.cancel()

if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("-p","--port",type=int,default=8765,help="port to listen on")
    port=ap.parse_args().port
    if IS_ROOT: print("WARNING: running as root. The web terminal has full control of this computer.\n")
    print(f"\nOpen http://127.0.0.1:{port}/#{TOKEN}\n")
    uvicorn.run(app,host="127.0.0.1",port=port,log_level="warning")
