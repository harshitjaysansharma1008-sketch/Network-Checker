import socket
import subprocess
import platform
import threading
import time
import webbrowser
import json
from flask import Flask, jsonify, Response

app = Flask(__name__)

# ============================================================
# STATE
# ============================================================

GRAPH = {
    "nodes": {},
    "edges": []
}

LOCK = threading.Lock()


# ============================================================
# LOCAL MACHINE
# ============================================================

def get_local_info():

    hostname = socket.gethostname()

    try:
        ip = socket.gethostbyname(hostname)
    except:
        ip = "127.0.0.1"

    return hostname, ip


# ============================================================
# FAST ARP DISCOVERY
# ============================================================

def discover_network():

    try:

        if platform.system() == "Windows":

            result = subprocess.run(
                ["arp", "-a"],
                capture_output=True,
                text=True,
                timeout=5
            )

        else:

            result = subprocess.run(
                ["arp", "-a"],
                capture_output=True,
                text=True,
                timeout=5
            )

        ips = []

        for line in result.stdout.splitlines():

            parts = line.split()

            for part in parts:

                if part.count(".") == 3:

                    try:

                        socket.inet_aton(part)

                        if part not in ips:
                            ips.append(part)

                    except:
                        pass

        return ips

    except Exception as e:

        print("Discovery error:", e)

        return []


# ============================================================
# QUICK PORT CHECK
# ============================================================

def check_port(ip, port, timeout=0.15):

    try:

        s = socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM
        )

        s.settimeout(timeout)

        result = s.connect_ex(
            (ip, port)
        )

        s.close()

        return result == 0

    except:

        return False


# ============================================================
# IDENTIFY MACHINE
# ============================================================

def identify_machine(ip):

    info = {
        "ip": ip,
        "hostname": ip,
        "type": "machine",
        "services": []
    }

    # Try reverse DNS VERY quickly
    try:

        old_timeout = socket.getdefaulttimeout()

        socket.setdefaulttimeout(0.2)

        info["hostname"] = socket.gethostbyaddr(ip)[0]

        socket.setdefaulttimeout(old_timeout)

    except:

        pass


    # Common services

    ports = {
        22: "SSH",
        80: "HTTP",
        443: "HTTPS",
        445: "SMB",
        3389: "RDP",
        3306: "MySQL",
        5432: "PostgreSQL",
        8000: "HTTP",
        8080: "HTTP",
        11434: "Ollama"
    }


    for port, service in ports.items():

        if check_port(ip, port):

            info["services"].append(
                {
                    "port": port,
                    "name": service
                }
            )


    # Guess type

    service_names = [
        x["name"]
        for x in info["services"]
    ]


    if "Ollama" in service_names:

        info["type"] = "AI Server"

    elif "MySQL" in service_names or \
         "PostgreSQL" in service_names:

        info["type"] = "Database"

    elif "SSH" in service_names:

        info["type"] = "Server"

    elif "RDP" in service_names:

        info["type"] = "Windows PC"


    return info


# ============================================================
# UPDATE GRAPH
# ============================================================

def update_graph():

    hostname, local_ip = get_local_info()

    while True:

        print("\nScanning network...")

        ips = discover_network()

        print(
            "Found",
            len(ips),
            "possible devices"
        )

        with LOCK:

            # Controller node

            GRAPH["nodes"][local_ip] = {

                "id": local_ip,

                "label": hostname,

                "ip": local_ip,

                "type": "Controller",

                "services": []

            }


        # Process machines

        for ip in ips:

            if ip == local_ip:
                continue

            try:

                print("Checking:", ip)

                info = identify_machine(ip)

                with LOCK:

                    GRAPH["nodes"][ip] = {

                        "id": ip,

                        "label": info["hostname"],

                        "ip": ip,

                        "type": info["type"],

                        "services": info["services"]

                    }

                    # Controller → machine

                    edge_exists = any(

                        e["source"] == local_ip and
                        e["target"] == ip

                        for e in GRAPH["edges"]

                    )

                    if not edge_exists:

                        GRAPH["edges"].append({

                            "source": local_ip,

                            "target": ip,

                            "type": "LAN"

                        })


            except Exception as e:

                print(
                    "Error:",
                    ip,
                    e
                )


        print(
            "Graph:",
            len(GRAPH["nodes"]),
            "nodes /",
            len(GRAPH["edges"]),
            "edges"
        )

        # Update every 10 seconds

        time.sleep(10)


# ============================================================
# API
# ============================================================

@app.route("/graph")
def graph():

    with LOCK:

        return jsonify(GRAPH)


# ============================================================
# 3D FRONTEND
# ============================================================

@app.route("/")
def index():

    return Response(
r"""
<!DOCTYPE html>

<html>

<head>

<meta charset="UTF-8">

<title>Live 3D Network</title>

<style>

html, body {

    margin: 0;

    width: 100%;
    height: 100%;

    overflow: hidden;

    background: #05070a;

    font-family: Arial;

}

#info {

    position: absolute;

    top: 15px;
    left: 15px;

    color: white;

    background: rgba(0,0,0,.7);

    padding: 12px 16px;

    border-radius: 10px;

    z-index: 10;

}

#status {

    color: #00ff88;

}

</style>

</head>

<body>

<div id="info">

<b>LIVE NETWORK</b>

<div id="status">
Starting discovery...
</div>

</div>


<script type="importmap">

{

    "imports": {

        "three":
        "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",

        "three/addons/":
        "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"

    }

}

</script>


<script type="module">

import * as THREE
from "three";

import {
    OrbitControls
}
from "three/addons/controls/OrbitControls.js";


const scene =
    new THREE.Scene();

scene.background =
    new THREE.Color(0x05070a);


const camera =
    new THREE.PerspectiveCamera(

        70,

        window.innerWidth /
        window.innerHeight,

        0.1,

        10000

    );


camera.position.z = 600;


const renderer =
    new THREE.WebGLRenderer({

        antialias: true

    });


renderer.setSize(

    window.innerWidth,
    window.innerHeight

);


document.body.appendChild(
    renderer.domElement
);


const controls =
    new OrbitControls(

        camera,
        renderer.domElement

    );


controls.enableDamping = true;


scene.add(

    new THREE.AmbientLight(
        0xffffff,
        1.5
    )

);


const objects = {};

const lines = {};


function colorForType(type) {

    if (type === "Controller")
        return 0x00ff88;

    if (type === "AI Server")
        return 0xff00ff;

    if (type === "Database")
        return 0xffaa00;

    if (type === "Server")
        return 0x00aaff;

    if (type === "Windows PC")
        return 0x4488ff;

    return 0xffffff;

}


function createNode(node) {

    if (objects[node.id])
        return;


    const geometry =
        new THREE.SphereGeometry(

            node.type === "Controller"
                ? 25
                : 18,

            24,
            24

        );


    const material =
        new THREE.MeshStandardMaterial({

            color:
                colorForType(node.type),

            emissive:
                colorForType(node.type),

            emissiveIntensity:
                0.25

        });


    const mesh =
        new THREE.Mesh(

            geometry,
            material

        );


    mesh.position.set(

        (Math.random() - .5) * 500,

        (Math.random() - .5) * 400,

        (Math.random() - .5) * 400

    );


    mesh.userData = node;


    scene.add(mesh);

    objects[node.id] = mesh;


    // Label

    const canvas =
        document.createElement(
            "canvas"
        );

    const ctx =
        canvas.getContext("2d");

    canvas.width = 512;
    canvas.height = 100;

    ctx.fillStyle = "white";

    ctx.font =
        "32px Arial";

    ctx.fillText(

        node.label +
        " [" +
        node.ip +
        "]",

        10,
        40

    );


    const texture =
        new THREE.CanvasTexture(
            canvas
        );


    const spriteMaterial =
        new THREE.SpriteMaterial({

            map: texture

        });


    const sprite =
        new THREE.Sprite(
            spriteMaterial
        );


    sprite.scale.set(
        140,
        28,
        1
    );


    sprite.position.y =
        35;


    mesh.add(sprite);

}


function createEdge(edge) {

    const key =
        edge.source +
        "-" +
        edge.target;


    if (lines[key])
        return;


    const a =
        objects[edge.source];

    const b =
        objects[edge.target];


    if (!a || !b)
        return;


    const geometry =
        new THREE.BufferGeometry();


    geometry.setFromPoints([

        a.position,
        b.position

    ]);


    const material =
        new THREE.LineBasicMaterial({

            color: 0x3366ff

        });


    const line =
        new THREE.Line(

            geometry,
            material

        );


    scene.add(line);

    lines[key] = line;

}


async function updateGraph() {

    try {

        const response =
            await fetch(
                "/graph"
            );


        const data =
            await response.json();


        for (
            const id in data.nodes
        ) {

            createNode(
                data.nodes[id]
            );

        }


        for (
            const edge of data.edges
        ) {

            createEdge(edge);

        }


        document
            .getElementById("status")
            .innerText =

            Object.keys(
                data.nodes
            ).length +

            " machines • " +

            data.edges.length +

            " connections • LIVE";


    }

    catch(error) {

        console.log(error);

    }

}


// Continuously refresh

setInterval(

    updateGraph,

    2000

);


updateGraph();


function animate() {

    requestAnimationFrame(
        animate
    );


    // Slowly rotate entire scene

    scene.rotation.y +=
        0.0005;


    // Update connection positions

    for (
        const key in lines
    ) {

        const line =
            lines[key];

        const parts =
            key.split("-");

        const a =
            objects[parts[0]];

        const b =
            objects[parts[1]];


        if (!a || !b)
            continue;


        line.geometry
            .setFromPoints([

                a.position,
                b.position

            ]);

    }


    controls.update();

    renderer.render(
        scene,
        camera
    );

}


animate();


window.addEventListener(

    "resize",

    () => {

        camera.aspect =
            window.innerWidth /
            window.innerHeight;

        camera.updateProjectionMatrix();

        renderer.setSize(

            window.innerWidth,
            window.innerHeight

        );

    }

);

</script>

</body>

</html>
""",
mimetype="text/html"
)


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    print()
    print("========================================")
    print("      LIVE 3D NETWORK DISCOVERY")
    print("========================================")
    print()

    # Start discovery in background

    threading.Thread(

        target=update_graph,

        daemon=True

    ).start()


    # Start browser

    threading.Timer(

        1.5,

        lambda:
        webbrowser.open(
            "http://127.0.0.1:5000"
        )

    ).start()


    print(
        "Open: http://127.0.0.1:5000"
    )

    print(
        "Discovery running in background..."
    )

    print()


    app.run(

        host="127.0.0.1",

        port=5000,

        debug=False,

        threaded=True

    )
