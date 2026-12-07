import concurrent.futures, ipaddress, json, os, platform, socket, subprocess, time
from datetime import datetime

DEFAULT_PORTS={22:"SSH",23:"Telnet",53:"DNS",80:"HTTP",135:"RPC",139:"NetBIOS",443:"HTTPS",445:"SMB",3389:"RDP",3306:"MySQL",5432:"PostgreSQL",6379:"Redis",8000:"HTTP",8080:"HTTP",8081:"HTTP",8888:"Jupyter",11434:"Ollama",5000:"Flask",5678:"n8n",7860:"Gradio"}

def local_identity():
    name=socket.gethostname(); ips=[]
    try:
        for item in socket.getaddrinfo(name,None, socket.AF_INET):
            ip=item[4][0]
            if not ip.startswith("127."): ips.append(ip)
    except OSError: pass
    ip=next((x for x in ips if x.startswith(("192.168.","10.","172."))), ips[0] if ips else "127.0.0.1")
    return name,ip

def subnet_for(ip):
    try: return str(ipaddress.ip_network(ip+"/24", strict=False))
    except ValueError: return "Unavailable"

def default_gateway():
    """Return the Windows default IPv4 next hop when the routing table exposes one."""
    try:
        result=subprocess.run(["route","print","-4"],capture_output=True,text=True,timeout=4,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        for line in result.stdout.splitlines():
            fields=line.split()
            if len(fields)>=4 and fields[0]=="0.0.0.0" and fields[1]=="0.0.0.0":
                gateway=fields[2]
                if ipaddress.ip_address(gateway).is_private: return gateway
    except Exception: pass
    return None

def local_tcp_connections(local_ip):
    """Actual connections from this host; never inferred from a port scan."""
    connections=[]
    try:
        import psutil
        for c in psutil.net_connections(kind="tcp"):
            if not c.raddr or not c.laddr or c.status not in ("ESTABLISHED","SYN_SENT","CLOSE_WAIT"):
                continue
            remote=getattr(c.raddr,"ip",c.raddr[0]); remote_port=getattr(c.raddr,"port",c.raddr[1])
            source=getattr(c.laddr,"ip",c.laddr[0]); source_port=getattr(c.laddr,"port",c.laddr[1])
            try:
                if not ipaddress.ip_address(remote).is_private: continue
            except ValueError: continue
            process=None
            try: process=psutil.Process(c.pid).name() if c.pid else None
            except Exception: pass
            connections.append({"source_ip":source or local_ip,"source_port":source_port,"target_ip":remote,"target_port":remote_port,"pid":c.pid,"process":process,"status":c.status})
    except Exception: pass
    return connections

def arp_devices():
    try:
        result=subprocess.run(["arp","-a"],capture_output=True,text=True,timeout=4,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        found=[]
        for line in result.stdout.splitlines():
            parts=line.split()
            for part in parts:
                try:
                    parsed=ipaddress.ip_address(part)
                    # ARP output may include interface broadcasts; they are not devices.
                    if parsed.is_private and not parsed.is_multicast and not str(parsed).endswith(".255") and str(parsed) not in found:
                        found.append(str(parsed))
                except ValueError: continue
        return found
    except Exception: return []

def arp_records():
    """Private ARP cache records with MAC when Windows exposes it."""
    records={}
    try:
        result=subprocess.run(["arp","-a"],capture_output=True,text=True,timeout=4,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        for line in result.stdout.splitlines():
            parts=line.split()
            if len(parts)<2: continue
            try:
                ip=ipaddress.ip_address(parts[0])
                if ip.is_private and not str(ip).endswith(".255"):
                    mac=next((x for x in parts[1:] if x.count("-")==5 or x.count(":")==5),None)
                    records[str(ip)]={"mac":mac}
            except ValueError: continue
    except Exception: pass
    return records

def local_network_details(local_ip):
    details={"subnet_mask":None,"interfaces":[],"firewall":"Unavailable"}
    try:
        import psutil
        for name,addresses in psutil.net_if_addrs().items():
            for address in addresses:
                if address.family==socket.AF_INET:
                    details["interfaces"].append({"name":name,"ip":address.address,"mask":address.netmask})
                    if address.address==local_ip: details["subnet_mask"]=address.netmask
    except Exception: pass
    try:
        r=subprocess.run(["netsh","advfirewall","show","allprofiles","state"],capture_output=True,text=True,timeout=4,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        states=[line.strip() for line in r.stdout.splitlines() if line.strip().lower().startswith("state")]
        details["firewall"]="; ".join(states) if states else "Unavailable"
    except Exception: pass
    return details

def ping(ip):
    try:
        args=["ping","-n" if platform.system()=="Windows" else "-c","1","-w" if platform.system()=="Windows" else "-W","600",ip]
        r=subprocess.run(args,capture_output=True,text=True,timeout=2,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        import re
        m=re.search(r"(?:time[=<]|Average = )\s*(\d+)",r.stdout,re.I)
        return r.returncode==0, int(m.group(1)) if m else None
    except Exception: return False,None

def port_open(ip,port,timeout):
    try:
        with socket.create_connection((ip,port),timeout=timeout): return True
    except OSError: return False

def classify(services, hostname, local=False):
    names={s["name"] for s in services}; low=hostname.lower()
    if local:return "Controller"
    if "Ollama" in names or any(x in low for x in ("gpu","ai")):return "AI Server"
    if {"MySQL","PostgreSQL","Redis"}&names:return "Database"
    if "SSH" in names:return "Server"
    if "RDP" in names:return "Windows PC"
    return "Unknown Device"

def estimate_role(info):
    """Heuristic label only; never upgrades an estimate into a verified fact."""
    if info["type"]!="Unknown Device":
        return info["type"], 0.85, "Observed service signature"
    name=info.get("hostname","").lower(); ip=info.get("ip","")
    if any(word in name for word in ("router","switch","gateway","firewall","forti","palo")):
        return "Network Device (estimated)", .60, "Hostname suggests network infrastructure"
    if any(word in name for word in ("nas","storage","synology","qnap")):
        return "NAS (estimated)", .60, "Hostname suggests network storage"
    if ip.endswith(".1"):
        return "Gateway (estimated)", .40, "Common gateway address convention only"
    return "Unknown Device", 0.0, "No reliable device-role evidence"

def inspect_device(ip, ports, timeout):
    reachable, latency=ping(ip); hostname=ip
    try:
        old=socket.getdefaulttimeout(); socket.setdefaulttimeout(.35); hostname=socket.gethostbyaddr(ip)[0]; socket.setdefaulttimeout(old)
    except Exception: socket.setdefaulttimeout(None)
    services=[]
    for port,name in ports.items():
        if port_open(ip,int(port),timeout): services.append({"port":int(port),"name":name})
    info={"ip":ip,"hostname":hostname,"services":services,"status":"ONLINE" if reachable or services else "UNKNOWN","latency":latency,"type":classify(services,hostname)}
    info["type"],info["type_confidence"],info["classification_reason"]=estimate_role(info)
    return info

def local_metrics():
    data={"cpu":None,"ram":None,"disk":None,"sent":None,"received":None}
    try:
        import psutil
        data.update(cpu=round(psutil.cpu_percent(),1),ram=round(psutil.virtual_memory().percent,1),disk=round(psutil.disk_usage(os.getcwd()).percent,1))
        io=psutil.net_io_counters(); data.update(sent=io.bytes_sent,received=io.bytes_recv)
    except Exception: pass
    return data

def docker_containers():
    try:
        r=subprocess.run(["docker","ps","--format","{{json .}}"],capture_output=True,text=True,timeout=3,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return [json.loads(x) for x in r.stdout.splitlines() if x.strip()]
    except Exception:return []
