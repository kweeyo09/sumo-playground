"""Build the schematic Phaya Thai Road corridor networks (600 m, 3 lanes + sidewalk per direction,
mid-block zebra at x=300). Approach segments D-C and C-E (60 m) carry the speed-table speed."""
import subprocess, itertools
def write(name, tls, slow, stagger=False):
    ntype = 'traffic_light" tlType="static' if tls else 'priority'
    open('n.nod.xml','w').write(f'''<nodes>
 <node id="A" x="0" y="0"/><node id="D" x="240" y="0"/>
 <node id="C" x="300" y="0" type="{ntype}"/>
 <node id="E" x="360" y="0"/><node id="B" x="600" y="0"/></nodes>''')
    v = 16.67; s = 8.33 if slow else 16.67
    edges = [("AD","A","D",v),("DC","D","C",s),("CE","C","E",s),("EB","E","B",v),
             ("BE","B","E",v),("EC","E","C",s),("CD","C","D",s),("DA","D","A",v)]
    open('n.edg.xml','w').write('<edges>\n'+'\n'.join(
        f' <edge id="{i}" from="{f}" to="{t}" numLanes="3" speed="{sp}" sidewalkWidth="3.0"/>' for i,f,t,sp in edges)+'\n</edges>')
    pr = 'true' if tls else 'false'
    if stagger:   # two separate crossings with a refuge on the centre line: each carriageway is signalled on its own
        open('n.con.xml','w').write('<connections><crossing node="C" edges="CE" priority="true" width="4"/>'
                                    '<crossing node="C" edges="EC" priority="true" width="4"/></connections>')
    else:
        open('n.con.xml','w').write(f'<connections><crossing node="C" edges="CE EC" priority="{pr}" width="4"/></connections>')
    subprocess.run(['netconvert','-n','n.nod.xml','-e','n.edg.xml','-x','n.con.xml','--walkingareas','true',
                    '--no-turnarounds','true','--junctions.join','false','-o',f'{name}.net.xml'],check=True,capture_output=True)
for tls, slow in itertools.product([0,1],[0,1]):
    write(f"{'signal' if tls else 'zebra'}_{'30' if slow else '60'}", tls, slow)
for slow in (0, 1):
    write(f"stagger_{'30' if slow else '60'}", 1, slow, stagger=True)
print("built")
