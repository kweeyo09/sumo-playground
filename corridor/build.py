"""Build a 4-junction corridor (schematic Phaya Thai Road): main road W-E, 3 lanes each way,
side streets at 4 signalised junctions 300 m apart, sidewalks + crossings, bus stops."""
import subprocess
J = [300, 600, 900, 1200]
nod = ['<node id="W" x="0" y="0"/>', '<node id="E" x="1500" y="0"/>']
edg = []
for i, x in enumerate(J, 1):
    nod.append(f'<node id="J{i}" x="{x}" y="0" type="traffic_light"/>')
    nod.append(f'<node id="N{i}" x="{x}" y="180"/><node id="S{i}" x="{x}" y="-180"/>')
    edg.append(f'<edge id="N{i}J{i}" from="N{i}" to="J{i}" numLanes="2" speed="11.1" sidewalkWidth="2.5"/>')
    edg.append(f'<edge id="J{i}N{i}" from="J{i}" to="N{i}" numLanes="2" speed="11.1" sidewalkWidth="2.5"/>')
    edg.append(f'<edge id="S{i}J{i}" from="S{i}" to="J{i}" numLanes="2" speed="11.1" sidewalkWidth="2.5"/>')
    edg.append(f'<edge id="J{i}S{i}" from="J{i}" to="S{i}" numLanes="2" speed="11.1" sidewalkWidth="2.5"/>')
chain = ["W", "J1", "J2", "J3", "J4", "E"]
for a, b in zip(chain, chain[1:]):
    edg.append(f'<edge id="{a}{b}" from="{a}" to="{b}" numLanes="3" speed="16.67" sidewalkWidth="3"/>')
    edg.append(f'<edge id="{b}{a}" from="{b}" to="{a}" numLanes="3" speed="16.67" sidewalkWidth="3"/>')
open("c.nod.xml", "w").write("<nodes>" + "".join(nod) + "</nodes>")
open("c.edg.xml", "w").write("<edges>" + "".join(edg) + "</edges>")
subprocess.run(["netconvert", "-n", "c.nod.xml", "-e", "c.edg.xml", "--crossings.guess", "--walkingareas",
                "--no-turnarounds", "--tls.cycle.time", "120", "--tls.default-type", "static",
                "--tls.crossing-min.time", "8", "--tls.crossing-clearance.time", "6", "--tls.left-green.time", "0",
                "-o", "corridor.net.xml"], check=True)
print("ok")
