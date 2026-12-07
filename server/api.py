import csv, io, os, threading
from flask import Flask, Response, jsonify, request, send_from_directory
from server.state import NetworkState

def create_app():
 root=os.path.abspath(os.path.join(os.path.dirname(__file__),"..")); web=os.path.join(root,"web"); app=Flask(__name__,static_folder=web,static_url_path="")
 state=NetworkState(root); threading.Thread(target=state.worker,daemon=True,name="network-discovery").start()
 @app.get("/")
 def index(): return send_from_directory(web,"index.html")
 @app.get("/api/graph")
 def graph(): return jsonify(state.graph())
 @app.post("/api/scan")
 def scan(): threading.Thread(target=state.scan,daemon=True).start(); return jsonify({"ok":True})
 @app.post("/api/restart")
 def restart():
  state.reset()
  threading.Thread(target=state.scan,daemon=True).start()
  return jsonify({"ok":True,"message":"Live discovery reset"})
 @app.post("/api/ping/<node_id>")
 def ping_node(node_id): return jsonify(state.ping_node(node_id))
 @app.post("/api/probe/<node_id>")
 def probe_node(node_id): return jsonify(state.probe_node(node_id))
 @app.post("/api/trace/<node_id>")
 def trace_node(node_id): return jsonify(state.trace_node(node_id))
 @app.post("/api/pause")
 def pause(): state.running=not state.running; state.event("info","Discovery resumed" if state.running else "Discovery paused"); return jsonify({"running":state.running})
 @app.get("/api/config")
 def config(): return jsonify(state.config)
 @app.post("/api/config")
 def config_post(): state.configure(request.get_json(force=True)); return jsonify({"ok":True,"config":state.config})
 @app.get("/api/history")
 def history(): return jsonify(state.db.snapshots())
 @app.get("/api/export/<kind>")
 def export(kind):
  data=state.graph()
  if kind=="csv":
   out=io.StringIO(); w=csv.DictWriter(out,fieldnames=["id","hostname","ip","type","status","services"]); w.writeheader(); [w.writerow({**n,"services":", ".join(s["name"]+":"+str(s["port"]) for s in n.get("services",[]))}) for n in data["nodes"].values()]
   return Response(out.getvalue(),mimetype="text/csv",headers={"Content-Disposition":"attachment; filename=network-checker.csv"})
  return Response(__import__("json").dumps({"nodes":list(data["nodes"].values()),"edges":data["edges"],"timestamp":data["status"]["last_scan"]},indent=2),mimetype="application/json",headers={"Content-Disposition":"attachment; filename=network-topology.json"})
 return app
