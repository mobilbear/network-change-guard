import ctypes as C
import os, subprocess as sp, threading, time, queue, ipaddress, traceback
from pathlib import Path

import argparse
import json

LANG = "en"
NL = "\n"
MESSAGES = json.loads(Path(__file__).with_name("languages.json").read_text(encoding="utf-8"))

def tr(key):
    return MESSAGES[LANG][key]

def result(key, code):
    return tr(key) + " — " + (tr("fail") + f" ({code})" if code else tr("ok"))

def transition(key, old, new):
    pair = f"{old} → {new}"
    if LANG == "ar":
        pair = "\u202a" + pair + "\u202c"
    return tr(key) + " | " + pair


def run(name, *args, capture=False, timeout=20):
    return sp.run([str(Path(os.environ['SystemRoot'])/'System32'/name),*args],
                  capture_output=capture, timeout=timeout, check=True).stdout

def zone():
    buf=C.create_string_buffer(512)
    if C.windll.kernel32.GetDynamicTimeZoneInformation(buf)==-1:
        raise ValueError(tr('unknown')+' — '+tr('zone'))
    key=buf.raw[172:428].decode('utf-16le').split(chr(0))[0]
    if not key:
        raise ValueError(tr('unknown')+' — '+tr('zone'))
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
        raise ValueError(tr('unknown')+' — '+tr('session'))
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

import uuid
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
        raise ValueError(tr('unknown')+' — '+tr('country'))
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
            raise ValueError(tr('unknown')+' — '+tr('wifi'))
        guid=C.create_string_buffer(ids[0])
        p=C.c_void_p()
        size=C.c_uint()
        # current_connection = 7. Read only connection state, mode and profile.
        self.check(self.api.WlanQueryInterface(self.h,guid,7,None,C.byref(size),C.byref(p),None))
        try:
            if size.value<520 or C.c_uint.from_address(p.value).value!=1:
                raise ValueError(tr('unknown')+' — '+tr('changed'))
            name=C.wstring_at(p.value+8,256).split(chr(0))[0]
            if not name or C.c_uint.from_address(p.value+4).value not in (0,4):
                raise ValueError(tr('unknown')+' — '+tr('wifi'))
            return ids[0],name
        finally:
            self.api.WlanFreeMemory(p)

def sample(last,base):
    addr=ip()
    if addr==last:
        return last,None
    cc=country(addr)
    if ip()!=addr:
        raise ValueError(tr('unknown')+' — '+tr('changed'))
    print(tr('country'), addr, cc)
    return addr,cc if cc!=base else None

def network(w,target,delete):
    if w.current()!=target:
        raise ValueError(tr('unknown')+' — '+tr('skip'))
    guid=C.create_string_buffer(target[0])
    d=w.api.WlanDisconnect(w.h,guid,None)
    msg = result('disconnect', d)
    if delete:
        f=w.api.WlanDeleteProfile(w.h,guid,C.c_wchar_p(target[1]),None)
        msg += NL + result('delete', f)
    else:
        msg += NL + tr('keep')
    time.sleep(1)
    return msg + NL + tr('on' if w.connected() else 'off')

def kill():
    ids=targets()
    if not ids:
        return tr('none')
    run('taskkill.exe','/F','/T',*[x for i in ids for x in ('/PID',str(i))])
    return result('kill', 0)

def popup(message):
    flags = 0x50030 | (0x180000 if LANG == 'ar' else 0)
    if not C.windll.user32.MessageBoxW(None, message, 'Network Change Guard v4.1', flags):
        print(tr('fail'), message)

def react(w,target,live,delete,reason):
    action = NL.join(tr(k) for k in ('disconnect', 'delete' if delete else 'keep', 'kill'))
    if not live:
        popup(NL.join([tr('dry'), reason, tr('sim'), action, tr('stop')]))
        return
    with ThreadPoolExecutor(2) as pool:
        jobs=[pool.submit(network,w,target,delete),pool.submit(kill)]
        popup(NL.join([reason, tr('busy'), action]))
        lines=[reason]
        for job in jobs:
            try:
                lines.append(job.result())
            except Exception as e:
                lines.append(tr('fail')+' '+str(e))
    lines.append(tr('stop'))
    print(*lines,sep="\n")
    popup("\n".join(lines))

def ipwatch(last,base,q,stop):
    while not stop.wait(5):
        try:
            last,changed=sample(last,base)
            if changed:
                q.put((True, transition('country', base, changed) + f' ({last})'))
                return
        except Exception as e:
            print(tr('country'), tr('unknown'), e)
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
            print(tr('zone'), tr('unknown'), e)
            time.sleep(1)
            continue
        if now!=z:
            return False, transition('zone', z, now)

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
        print('Network Change Guard v4.1 |', last, base, z)
        print('Wi-Fi:', repr(target[1]), uuid.UUID(bytes_le=target[0]))
        print(tr('warn'))
        print(tr('country'), '|', tr('delete'))
        print(tr('zone'), '|', tr('keep'))
        print(tr('both'), '|', tr('disconnect'), NL + tr('kill'))
        print('PID:', targets())
        token='LIVE FORGET '+base
        mode=input(tr('prompt') + NL + token + NL + '> ').strip()
        if mode and (mode!=token or not C.windll.shell32.IsUserAnAdmin()):
            raise ValueError(tr('unknown')+' — '+tr('auth'))
        if ip()!=last or zone()!=z or w.current()!=target:
            raise ValueError(tr('unknown')+' — '+tr('changed'))
        print(tr('armed'), tr('live' if mode else 'dry'), '|', tr('hint'))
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
    parser = argparse.ArgumentParser()
    parser.add_argument('--lang', choices=MESSAGES.keys(), default='en')
    LANG = parser.parse_args().lang
    try:
        main()
    except Exception:
        traceback.print_exc()
    input(tr('exit'))
