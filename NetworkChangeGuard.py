import ctypes as C
import os, subprocess as sp, threading, time, queue, ipaddress, traceback
from pathlib import Path

def run(name, *args, capture=False, timeout=20):
    return sp.run([str(Path(os.environ['SystemRoot'])/'System32'/name),*args],
                  capture_output=capture, timeout=timeout, check=True).stdout

def zone():
    buf=C.create_string_buffer(512)
    if C.windll.kernel32.GetDynamicTimeZoneInformation(buf)==-1:
        raise RuntimeError('Cannot read time zone')
    key=buf.raw[172:428].decode('utf-16le').split(chr(0))[0]
    if not key:
        raise RuntimeError('Empty zone ID')
    return key

def ip():
    raw=run('curl.exe','-q','-4','--noproxy','*','-fsS','--max-time','4',
            'https://api.ipify.org',capture=True,timeout=5)
    return str(ipaddress.IPv4Address(raw.decode().strip()))

def targets():
    # Snapshot before launching the PowerShell network helper.
    from ctypes import wintypes as W
    class Entry(C.Structure):
        _fields_=[('size',W.DWORD),('usage',W.DWORD),('pid',W.DWORD),
                  ('heap',C.c_size_t),('module',W.DWORD),('threads',W.DWORD),
                  ('parent',W.DWORD),('priority',W.LONG),('flags',W.DWORD),
                  ('name',W.WCHAR*260)]
    k=C.WinDLL('kernel32',use_last_error=True)
    def session(pid):
        n=W.DWORD()
        if k.ProcessIdToSessionId(pid,C.byref(n)):
            return n.value
    s=session(os.getpid())
    if not s:
        raise RuntimeError('No interactive session')
    k.CreateToolhelp32Snapshot.restype=W.HANDLE
    h=W.HANDLE(k.CreateToolhelp32Snapshot(2,0))
    p=Entry()
    p.size=C.sizeof(p)
    rows={}
    try:
        ok=k.Process32FirstW(h,C.byref(p))
        while ok:
            rows[p.pid]=(p.parent,p.name.lower())
            ok=k.Process32NextW(h,C.byref(p))
        if C.get_last_error()!=18:
            raise C.WinError(C.get_last_error())
    finally:
        k.CloseHandle(h)
    skip=set()
    pid=os.getpid()
    while pid in rows and pid not in skip:
        skip.add(pid)
        pid=rows[pid][0]
    names={'cmd.exe','powershell.exe','pwsh.exe','claude.exe'}
    return {i:n for i,(_,n) in rows.items() if n in names and i not in skip and session(i)==s}

CODES='AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split()

import json, uuid
from concurrent.futures import ThreadPoolExecutor

def lookup(url):
    return json.loads(run('curl.exe','-q','-4','--noproxy','*','-fsS',
                          '--max-time','5',url,capture=True,timeout=6))

def country(addr):
    with ThreadPoolExecutor(2) as pool:
        a,b=pool.map(lookup,['https://api.country.is/'+addr,'https://ipwho.is/'+addr])
    cc=a.get('country')
    if (cc not in CODES or b.get('success') is not True or b.get('country_code')!=cc
        or a.get('ip')!=addr or b.get('ip')!=addr):
        raise ValueError('country unknown or providers disagree')
    return cc

class WLAN:
    def __init__(self):
        self.api=C.WinDLL('wlanapi')
        self.h=C.c_void_p()
        self.check(self.api.WlanOpenHandle(2,None,C.byref(C.c_uint()),C.byref(self.h)))

    @staticmethod
    def check(code):
        if code:
            raise C.WinError(code)

    def connected(self):
        # WLAN_INTERFACE_INFO_LIST: two DWORDs, then GUID/WCHAR[256]/state.
        p=C.c_void_p()
        self.check(self.api.WlanEnumInterfaces(self.h,None,C.byref(p)))
        result=[]
        try:
            for i in range(C.c_uint.from_address(p.value).value):
                row=p.value+8+i*532
                if C.c_uint.from_address(row+528).value==1:
                    result.append(C.string_at(row,16))
        finally:
            self.api.WlanFreeMemory(p)
        return result

    def current(self):
        ids=self.connected()
        if len(ids)!=1:
            raise ValueError('Exactly one connected Wi-Fi adapter required')
        guid=C.create_string_buffer(ids[0])
        p=C.c_void_p()
        size=C.c_uint()
        # current_connection = 7. Read only connection state, mode and profile.
        self.check(self.api.WlanQueryInterface(self.h,guid,7,None,C.byref(size),C.byref(p),None))
        try:
            if size.value<520 or C.c_uint.from_address(p.value).value!=1:
                raise ValueError('Wi-Fi state changed')
            name=C.wstring_at(p.value+8,256).split(chr(0))[0]
            if not name or C.c_uint.from_address(p.value+4).value not in (0,4):
                raise ValueError('Saved Wi-Fi profile required')
            return ids[0],name
        finally:
            self.api.WlanFreeMemory(p)

def sample(last,base):
    addr=ip()
    if addr==last:
        return last,None
    cc=country(addr)
    if ip()!=addr:
        raise ValueError('IPv4 changed during lookup')
    print('New IPv4:',addr,cc)
    return addr,cc if cc!=base else None

def network(w,target,delete):
    if w.current()!=target:
        raise ValueError("当前 Wi-Fi 与启动时不同，未操作网卡或密码")
    guid=C.create_string_buffer(target[0])
    d=w.api.WlanDisconnect(w.h,guid,None)
    msg="断开请求已提交" if not d else f"断开请求失败 ({d})"
    if delete:
        f=w.api.WlanDeleteProfile(w.h,guid,C.c_wchar_p(target[1]),None)
        msg+= "，配置已删除" if not f else f"，删除失败 ({f})"
    else:
        msg+="，已保留密码，可能自动重连"
    time.sleep(1)
    return msg+("。仍有 Wi-Fi 连接！" if w.connected() else "。检查时 Wi-Fi 已断开。")

def kill():
    ids=targets()
    if not ids:
        return "未发现目标进程"
    run('taskkill.exe','/F','/T',*[x for i in ids for x in ('/PID',str(i))])
    return "目标进程树终止命令执行成功"

def popup(message):
    if not C.windll.user32.MessageBoxW(None,message,"Network Change Guard v4",0x50030):
        print("Popup failed:",message)

def react(w,target,live,delete,reason):
    action="断开 Wi-Fi、"+("删除配置和密码" if delete else "保留密码")+"、强制关闭 CLI 进程树"
    if not live:
        popup("演练｜"+reason+"\n正式模式将"+action+"。\n本次未执行任何操作。监控已停止。")
        return
    with ThreadPoolExecutor(2) as pool:
        jobs=[pool.submit(network,w,target,delete),pool.submit(kill)]
        popup(reason+"\n正在尝试"+action+"。\n操作无需确认。点确定查看结果。")
        lines=[reason]
        for job in jobs:
            try:
                lines.append(job.result())
            except Exception as e:
                lines.append("操作未完成或未验证，请手动检查："+str(e))
    lines.append("监控已停止。确认网络、VPN 和时区后重新启动。")
    print(*lines,sep="\n")
    popup("\n".join(lines))

def ipwatch(last,base,q,stop):
    while not stop.wait(5):
        try:
            last,changed=sample(last,base)
            if changed:
                q.put((True,f"出口国家变化：{base} → {changed} ({last})"))
                return
        except Exception as e:
            print("Country unverified:",e)
            stop.wait(10)

def watch(z,q):
    while True:
        try:
            return q.get(timeout=0.3)
        except queue.Empty:
            pass
        try:
            now=zone()
        except Exception as e:
            print("Zone unreadable:",e)
            time.sleep(1)
            continue
        if now!=z:
            return False,f"Windows 时区变化：{z} → {now}"

def main():
    k=C.windll.kernel32
    k.GetStdHandle.restype=C.c_void_p
    h=C.c_void_p(k.GetStdHandle(-10))
    mode=C.c_uint()
    if k.GetConsoleMode(h,C.byref(mode)):
        k.SetConsoleMode(h,(mode.value|128)&~64)
    w=WLAN()
    try:
        target=w.current()
        last=ip()
        base=country(last)
        z=zone()
        print('Network Change Guard v4 |',last,base,z)
        print('Wi-Fi profile:',repr(target[1]),'adapter:',uuid.UUID(bytes_le=target[0]))
        print('Verify country and zone. Country change DELETES profile. Zone trigger keeps password. Both disconnect Wi-Fi')
        print('and force kill session CMD/PowerShell/Claude trees. Password needed to reconnect.')
        print('Current targets:',targets())
        token='LIVE FORGET '+base
        mode=input('Enter = dry run. For real actions type '+token+': ').strip()
        if mode and (mode!=token or not C.windll.shell32.IsUserAnAdmin()):
            raise ValueError('Confirmation mismatch or administrator required')
        if ip()!=last or zone()!=z or w.current()!=target:
            raise ValueError('Baseline changed before arming')
        print('ARMED', 'LIVE' if mode else 'DRY RUN','| Ctrl+C stops. Restart if switching Wi-Fi.')
        q=queue.Queue()
        stop=threading.Event()
        threading.Thread(target=ipwatch,args=(last,base,q,stop),daemon=True).start()
        try:
            delete,reason=watch(z,q)
        finally:
            stop.set()
        react(w,target,bool(mode),delete,reason)
    finally:
        w.api.WlanCloseHandle(w.h,None)

if __name__=='__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
    input('STOPPED. Enter to exit.')
