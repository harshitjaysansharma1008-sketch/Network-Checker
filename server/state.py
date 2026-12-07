import concurrent.futures, json, os, threading, time, subprocess
from datetime import datetime
from discovery.providers import DEFAULT_PORTS, arp_records, default_gateway, docker_containers, inspect_device, local_identity, local_metrics, local_network_details, local_tcp_connections, ping, subnet_for
from storage.database import Database

class NetworkState:
 def __init__(self, root):
  self.lock=threading.RLock(); self.nodes={}; self.edges=[]; self.running=True; self.scanning=False; self.interval=10; self.last_scan=None; self.scan_generation=0; self.restart_requested=False; self.config_path=os.path.join(root,"config.json"); self.db=Database(os.path.join(root,"data","network.db")); self.events=self.db.events(); self.metrics=[]
  try:
   with open(self.config_path,encoding="utf8") as f:self.config=json.load(f)
  except Exception:self.config={"ports":DEFAULT_PORTS,"scan_interval":10,"port_timeout":.2,"show_offline":True}
  self.interval=int(self.config.get("scan_interval",10)); self.bootstrap()
 def event(self,kind,message,node=None):
  e=self.db.event(kind,message,node); self.events.insert(0,e); self.events=self.events[:100]
 def bootstrap(self):
  hostname,ip=local_identity(); now=datetime.now().isoformat(timespec="seconds")
  self.nodes[ip]={"id":ip,"hostname":hostname,"label":hostname,"ip":ip,"type":"Controller","status":"ONLINE","services":[],"latency":0,"first_seen":now,"last_seen":now,"metrics":local_metrics(),"local":True,"network":local_network_details(ip),"type_confidence":1.0,"classification_reason":"Local controller"}
  self.event("info",f"Controller initialized: {hostname}",ip)
 def graph(self):
  with self.lock:
   metrics=local_metrics(); self.metrics.append({"time":datetime.now().strftime("%H:%M:%S"),**metrics}); self.metrics=self.metrics[-45:]
   for n in self.nodes.values():
    if n.get("local"):n["metrics"]=metrics
   online=sum(n["status"]=="ONLINE" for n in self.nodes.values()); services=sum(len(n.get("services",[])) for n in self.nodes.values())
   verified=sum(1 for e in self.edges if e.get("verified")); physical=sum(1 for e in self.edges if e.get("type") in ("PHYSICAL","LLDP","SNMP"))
   return {"nodes":self.nodes,"edges":self.edges,"events":self.events,"metrics":self.metrics,"status":{"live":self.running,"scanning":self.scanning,"last_scan":self.last_scan,"next_scan":None,"subnet":subnet_for(next((n["ip"] for n in self.nodes.values() if n.get("local")),"127.0.0.1")),"devices":len(self.nodes),"online":online,"services":services,"relationships":len(self.edges),"verified_relationships":verified,"physical_relationships":physical,"alerts":sum(n["status"] in ("OFFLINE","WARNING") for n in self.nodes.values()),"providers":{"gateway":bool(default_gateway()),"arp":True,"tcp":True,"docker":any(n.get("type")=="Docker Container" for n in self.nodes.values()),"lldp":False,"snmp":False,"hyperv":False}}}
 def upsert_edge(self, edge):
  """Relationships are evidence objects, not a consequence of node discovery."""
  edge.setdefault("verified",False); edge.setdefault("confidence",0.0); edge.setdefault("last_seen",datetime.now().isoformat(timespec="seconds")); edge.setdefault("status","OBSERVED")
  old=next((e for e in self.edges if e["id"]==edge["id"]),None)
  if old: old.update(edge)
  else: self.edges.append(edge); self.event("relationship",f"{edge['type']} relationship observed",edge.get("target"))
 def add_address_group(self, ip, timestamp):
  """A visual address-group observation, explicitly not a topology claim."""
  subnet=subnet_for(ip)
  if subnet=="Unavailable": return
  group_id="address-group:"+subnet
  self.nodes.setdefault(group_id,{"id":group_id,"label":subnet,"hostname":"Address group "+subnet,"ip":subnet,"type":"Network Segment","status":"OBSERVED","services":[],"latency":None,"first_seen":timestamp,"last_seen":timestamp,"metrics":{},"discovery_sources":["private IPv4 address grouping"]})
  self.upsert_edge({"id":f"{group_id}|{ip}|address-group","source":group_id,"target":ip,"type":"DISCOVERY_GROUP","verified":False,"confidence":0.35,"evidence":"Same private IPv4 /24 address group; context only, not a physical or traffic relationship","details":{"subnet":subnet},"status":"CONTEXT"})
 def add_service_entities(self, host, timestamp):
  """Expose observed ports as virtual service entities for the ER-style view."""
  # Keep the fabric navigable: the most meaningful four observed services per host.
  for service in host.get("services",[])[:4]:
   sid=f"service:{host['id']}:{service['port']}"
   self.nodes[sid]={"id":sid,"label":f"{service['name']} :{service['port']}","hostname":service["name"],"ip":f":{service['port']}","type":"Service","status":"ONLINE","services":[],"latency":None,"first_seen":self.nodes.get(sid,{}).get("first_seen",timestamp),"last_seen":timestamp,"metrics":{},"virtual":True,"service":service,"discovery_sources":["successful local TCP service probe"]}
   self.upsert_edge({"id":f"{host['id']}|{sid}|hosts-service","source":host["id"],"target":sid,"type":"HOSTS_SERVICE","verified":True,"confidence":0.8,"evidence":f"TCP port {service['port']} reachable from controller","details":{"service":service["name"],"port":service["port"],"protocol":"TCP"},"status":"REACHABLE"})
 def ping_node(self, node_id):
  with self.lock:
   node=self.nodes.get(node_id)
  if not node or not node.get("ip") or not str(node["ip"]).count(".")==3:
   return {"ok":False,"message":"Ping is unavailable for this node."}
  reachable, latency=ping(node["ip"])
  with self.lock:
   if node_id in self.nodes:
    self.nodes[node_id]["latency"]=latency
    self.nodes[node_id]["status"]="ONLINE" if reachable else self.nodes[node_id].get("status","UNKNOWN")
   self.event("ping",f"Ping {'reply' if reachable else 'no reply'}: {node.get('hostname',node_id)}"+(f" ({latency} ms)" if latency is not None else ""),node_id)
  return {"ok":reachable,"latency":latency,"ip":node["ip"],"message":"Reply received" if reachable else "No ICMP reply"}
 def probe_node(self, node_id):
  with self.lock: node=self.nodes.get(node_id)
  if not node or not str(node.get("ip","")).count(".")==3: return {"ok":False,"message":"Service probe is unavailable for this node."}
  info=inspect_device(node["ip"],self.config.get("ports",DEFAULT_PORTS),float(self.config.get("port_timeout",.2)))
  with self.lock:
   if node_id in self.nodes:
    self.nodes[node_id].update(services=info["services"],latency=info["latency"],status=info["status"],type=info["type"],type_confidence=info.get("type_confidence"),classification_reason=info.get("classification_reason"),last_seen=datetime.now().isoformat(timespec="seconds"))
   self.event("probe",f"Service probe completed: {node.get('hostname',node_id)} ({len(info['services'])} open configured services)",node_id)
  return {"ok":True,"services":info["services"],"latency":info["latency"]}
 def trace_node(self, node_id):
  with self.lock: node=self.nodes.get(node_id)
  if not node or not str(node.get("ip","")).count(".")==3: return {"ok":False,"message":"Trace is unavailable for this node."}
  try:
   r=subprocess.run(["tracert","-d","-h","4","-w","600",node["ip"]],capture_output=True,text=True,timeout=8,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
   hops=[line.strip() for line in r.stdout.splitlines() if line.strip() and line.lstrip()[:1].isdigit()]
   self.event("trace",f"Route trace completed: {node.get('hostname',node_id)} ({len(hops)} hop lines)",node_id)
   return {"ok":True,"hops":hops[:4]}
  except Exception: return {"ok":False,"message":"Trace timed out or is unavailable."}
 def reset(self):
  """Forget the live discovery map and begin a fresh, independent scan."""
  with self.lock:
   self.scan_generation += 1
   self.restart_requested = True
   self.nodes, self.edges, self.metrics, self.events = {}, [], [], []
   self.last_scan = None
   self.bootstrap()
   self.event("info", "Live topology reset; starting fresh discovery")
 def scan(self):
  if self.scanning:return
  self.scanning=True
  generation=self.scan_generation
  try:
   local=next(n for n in self.nodes.values() if n.get("local")); arp=arp_records(); ips=[x for x in arp if x!=local["ip"]]
   self.event("scan",f"Scanning {len(ips)} cached ARP devices")
   # ARP creates only device inventory entries. It deliberately creates no topology edge.
   gateway=default_gateway()
   if gateway:
    now=datetime.now().isoformat(timespec="seconds")
    with self.lock:
     self.nodes.setdefault(gateway,{"id":gateway,"label":"Default Gateway","hostname":"Default Gateway","ip":gateway,"type":"Gateway","status":"ONLINE","services":[],"latency":None,"first_seen":now,"last_seen":now,"metrics":{},"discovery_sources":["routing table"]})
     self.upsert_edge({"id":f"{local['ip']}|{gateway}|gateway","source":local["ip"],"target":gateway,"type":"GATEWAY","verified":True,"confidence":1.0,"evidence":"Windows IPv4 default route","details":{"gateway":gateway},"status":"ACTIVE"})
   ports=self.config.get("ports",DEFAULT_PORTS); timeout=float(self.config.get("port_timeout",.2))
   with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    futures={pool.submit(inspect_device,ip,ports,timeout):ip for ip in ips}
    for future in concurrent.futures.as_completed(futures):
     try:
      info=future.result(); ip=info["ip"]; now=datetime.now().isoformat(timespec="seconds")
      with self.lock:
       if generation != self.scan_generation: return
       existed=ip in self.nodes; old=self.nodes.get(ip,{})
       info.update(id=ip,label=info["hostname"],first_seen=old.get("first_seen",now),last_seen=now,metrics=old.get("metrics",{}),mac=arp.get(ip,{}).get("mac") or old.get("mac"),discovery_sources=list(set(old.get("discovery_sources",[])+["ARP cache","ICMP/service probe"]))); self.nodes[ip]=info
       self.add_address_group(ip,now)
       self.add_service_entities(info,now)
       if not existed:self.event("discovery",f"Device discovered: {info['hostname']} ({ip})",ip)
       # A successful probe is an observed property of this device, not a
       # controller-to-device relationship. Services stay on the node; only
       # an actual connection-table observation may create a TCP edge.
       for service in info["services"]:
        self.event("service",f"{service['name']} :{service['port']} reachable on {info['hostname']}",ip)
     except Exception:continue
   self.add_tcp_connections(local)
   self.add_docker(local)
   with self.lock:
    if generation != self.scan_generation: return
    self.last_scan=datetime.now().isoformat(timespec="seconds"); self.db.snapshot({"nodes":self.nodes,"edges":self.edges})
  finally:
   self.scanning=False
   if self.restart_requested:
    self.restart_requested=False
    threading.Thread(target=self.scan,daemon=True,name="fresh-network-discovery").start()
 def add_tcp_connections(self, local):
  """Adds only sockets observed in the controller connection table."""
  for c in local_tcp_connections(local["ip"]):
   target=c["target_ip"]; now=datetime.now().isoformat(timespec="seconds")
   with self.lock:
    self.nodes.setdefault(target,{"id":target,"label":target,"hostname":target,"ip":target,"type":"Unknown Device","status":"ONLINE","services":[],"latency":None,"first_seen":now,"last_seen":now,"metrics":{},"discovery_sources":["local TCP connection table"]})
    self.upsert_edge({"id":f"{local['ip']}|{target}|tcp|{c['source_port']}|{c['target_port']}","source":local["ip"],"target":target,"type":"TCP_CONNECTION","verified":True,"confidence":1.0,"evidence":"psutil local TCP connection table","details":{"protocol":"TCP","source_port":c["source_port"],"port":c["target_port"],"pid":c["pid"],"process":c["process"],"state":c["status"]},"status":"ACTIVE"})
 def add_docker(self, local):
  containers=docker_containers()
  if not containers:return
  for c in containers:
   cid="docker:"+c.get("ID",c.get("Names","unknown")); name=c.get("Names",cid); now=datetime.now().isoformat(timespec="seconds")
   with self.lock:
    self.nodes[cid]={"id":cid,"label":name,"hostname":name,"ip":"local container","type":"Docker Container","status":"ONLINE" if "Up" in c.get("Status","") else "OFFLINE","services":[],"latency":None,"first_seen":self.nodes.get(cid,{}).get("first_seen",now),"last_seen":now,"metrics":{},"container":c}
    self.upsert_edge({"id":f"{local['ip']}|{cid}|docker","source":local["ip"],"target":cid,"type":"DOCKER","verified":True,"confidence":1.0,"evidence":"Local Docker CLI container inventory","details":{"container":name},"status":"ACTIVE"})
 def worker(self):
  while True:
   if self.running:self.scan()
   time.sleep(1 if not self.running else max(2,self.interval))
 def configure(self,data):
  with self.lock:
   for key in ("scan_interval","port_timeout","show_offline","alert_cpu_threshold","alert_ram_threshold"):
    if key in data:self.config[key]=data[key]
   if "ports" in data:self.config["ports"]=data["ports"]
   self.interval=max(5,int(self.config.get("scan_interval",10)))
   with open(self.config_path,"w",encoding="utf8") as f:json.dump(self.config,f,indent=2)
